import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import random
import unittest

from bondledger.demand import fit
from bondledger.engine import BookPricer, CONTEXT, receipt, verify
from bondledger.schedule import fraction, periods
from bondledger.schema import Bond, decode

ROOT = Path(__file__).resolve().parents[1]


def sample():
    return decode((ROOT / "examples/case-1.json").read_text())


def flat(q, rate="0"):
    q["market"]["curve"] = [{"date": "2120-01-01", "zero_pct": rate}]
    return q


class Economics(unittest.TestCase):
    def test_quantlib_reference(self):
        fixtures = json.loads((ROOT / "tests/quantlib-1.40.json").read_text())
        tolerance = D("1e-11")
        for case in fixtures["cases"]:
            with self.subTest(case=case["case"]):
                result = receipt(case["input"])["result"]
                for key in ("clean", "dirty", "accrued"):
                    self.assertLess(
                        abs(D(result[key]) - D(str(case[key]))), tolerance, key
                    )
                flows = result["flows"]
                self.assertEqual(
                    [flow["pay"] for flow in flows], list(case["payments"])
                )
                for flow in flows:
                    payable = D(flow["coupon"]) + D(flow["principal"])
                    expected = D(str(case["payments"][flow["pay"]]))
                    self.assertLess(abs(payable - expected), tolerance)

    def test_zero_coupon_one_payment(self):
        q = flat(sample(), "6")
        q["bond"].update(
            issue="2026-01-01", maturity="2028-06-15", coupon_pct="0", roll="Unadjusted"
        )
        r = receipt(q)["result"]
        self.assertEqual(len(r["flows"]), 1)
        with localcontext(CONTEXT):
            expected = 100 * (-D(".06") * 731 / 365).exp()
            self.assertLess(abs(D(r["dirty"]) - expected), D("1e-35"))
        self.assertEqual(D(r["accrued"]), 0)

    def test_icma_short_first_stub_and_leap(self):
        q = flat(sample())
        q["bond"].update(
            issue="2024-02-01", maturity="2024-08-31", coupon_pct="12", frequency=2
        )
        q["market"]["as_of"] = "2024-02-01"
        flows = receipt(q)["result"]["flows"]
        self.assertEqual(flows[0]["reference_start"], "2023-08-31")
        self.assertEqual(flows[0]["end"], "2024-02-29")
        self.assertAlmostEqual(float(flows[0]["coupon"]), 6 * 28 / 182)
        self.assertEqual(D(flows[1]["coupon"]), 6)

    def test_end_of_month_has_no_february_drift(self):
        q = sample()["bond"]
        q.update(issue="2024-01-01", maturity="2024-04-30", frequency=12)
        ends = [end for _, end, _ in periods(Bond.parse(q))]
        self.assertEqual([e.day for e in ends], [31, 29, 31, 30])
        q["eom"] = False
        self.assertEqual(
            [end.day for _, end, _ in periods(Bond.parse(q))], [30, 29, 30, 30]
        )

    def test_30e_not_isda(self):
        s, e = date(2024, 2, 29), date(2024, 3, 31)
        self.assertEqual(fraction("30E/360", s, e, s, e, 1), D(31) / 360)
        self.assertEqual(fraction("ACT/365F", s, e, s, e, 1), D(31) / 365)

    def test_following_delayed_final_coupon(self):
        q = flat(sample())
        q["bond"].update(issue="2023-06-30", maturity="2024-06-30", coupon_pct="8")
        q["market"].update(as_of="2024-07-01", holidays=["2024-07-01"])
        r = receipt(q)["result"]
        self.assertEqual(r["flows"][0]["pay"], "2024-07-02")
        self.assertEqual(D(r["dirty"]), 104)
        self.assertEqual(D(r["accrued"]), 4)
        q["market"]["as_of"] = "2024-07-02"
        r = receipt(q)["result"]
        self.assertEqual(D(r["dirty"]), 0)
        self.assertEqual(r["flows"], [])
        self.assertIsNone(r["duration"])

    def test_curve_interpolation_inside_and_exact_node(self):
        q = sample()
        q["bond"].update(coupon_pct="0", roll="Unadjusted")
        q["market"]["curve"] = [
            {"date": "2027-06-15", "zero_pct": "-1"},
            {"date": "2029-06-15", "zero_pct": "2"},
        ]
        for maturity in ("2027-06-15", "2028-06-15", "2029-06-15"):
            q["bond"]["maturity"] = maturity
            r = receipt(q)["result"]
            t = (date.fromisoformat(maturity) - date(2026, 6, 15)).days
            with localcontext(CONTEXT):
                a = D(".01")
                b = -D(".02") * 1096 / 365
                expected = 100 * (a + (b - a) * D(t - 365) / 731).exp()
                self.assertLess(abs(D(r["dirty"]) - expected), D("1e-34"))

    def test_randomized_accounting_risk_and_batch_parity(self):
        rng = random.Random(104729)
        for _ in range(100):
            q = flat(sample(), str(rng.randint(-4, 15)))
            q["bond"].update(
                frequency=rng.choice([1, 2, 4, 12]),
                coupon_pct=str(rng.randint(0, 17)),
                day_count=rng.choice(["ACT/365F", "30E/360", "ACT/ACT ICMA"]),
                maturity=str(date(2028, 1, 1) + timedelta(days=rng.randrange(4000))),
            )
            r = receipt(q)["result"]
            with localcontext(CONTEXT):
                dirty = D(r["dirty"])
                self.assertLess(
                    abs(D(r["clean"]) + D(r["accrued"]) - dirty), D("1e-34")
                )
                self.assertEqual(sum(D(f["pv"]) for f in r["flows"]), dirty)
                self.assertEqual(sum(D(f["principal"]) for f in r["flows"]), 100)
                self.assertEqual(
                    D(r["settlement_value"]), dirty * D(q["bond"]["face"]) / 100
                )
                prices = [D(s["clean"]) for s in r["shocks"]]
                self.assertEqual(prices, sorted(prices, reverse=True))
                self.assertEqual(prices[3], D(r["clean"]))
                self.assertGreaterEqual(D(r["dv01"]), 0)
            brief = BookPricer(q["market"]).quote(q["bond"])
            for key in brief:
                self.assertEqual(r[key], brief[key])

    def test_dv01_matches_central_difference(self):
        q = flat(sample(), "6")
        base = receipt(q)["result"]
        up = D(receipt(flat(q, "6.0001"))["result"]["dirty"])
        down = D(receipt(flat(q, "5.9999"))["result"]["dirty"])
        self.assertLess(abs((down - up) / D(".02") - D(base["dv01"])), D("1e-10"))

    def test_demand_power_law(self):
        obs = [{"price": str(p), "quantity": str(10000 // p**2)} for p in (1, 2, 4, 5)]
        obs.pop(2)  # Keep exact integer quantities for this reference power law.
        r = fit(obs)
        self.assertAlmostEqual(float(r["elasticity"]), -2)
        self.assertAlmostEqual(float(r["r_squared"]), 1)
        self.assertNotIn("elasticity", fit([]))
        self.assertNotIn("elasticity", fit([obs[0]] * 3))
        for point in obs:
            point["quantity"] = "2"
        self.assertIsNone(fit(obs)["r_squared"])


class Contract(unittest.TestCase):
    def test_receipt_survives_reuse_of_nested_request(self):
        request = sample()
        first = receipt(request)
        original = copy.deepcopy(first)
        request["bond"]["coupon_pct"] = "5.75"
        request["market"]["curve"][0]["zero_pct"] = "7.5"
        request["market"]["holidays"].clear()
        request["demand"][0]["quantity"] = "999"
        second = receipt(request)
        self.assertEqual(first, original)
        self.assertNotEqual(second["sha256"], first["sha256"])
        self.assertEqual(verify(first), original["sha256"])
        self.assertEqual(verify(second), second["sha256"])

    def test_replay_and_concurrent_context_independence(self):
        q = sample()
        with localcontext() as ctx:
            ctx.prec = 9
            baseline = receipt(q)
        with ThreadPoolExecutor(8) as pool:
            self.assertTrue(all(row == baseline for row in pool.map(receipt, [q] * 32)))
        self.assertEqual(verify(baseline), baseline["sha256"])
        for key in ("result", "input", "sha256", "model"):
            changed = copy.deepcopy(baseline)
            if key == "result":
                changed[key]["clean"] = "0"
            elif key == "input":
                changed[key]["bond"]["name"] = "Changed"
            else:
                changed[key] = "changed"
            with self.assertRaises(ValueError):
                verify(changed)

    def test_invalid_terms_and_market(self):
        for field, value in (
            ("frequency", True),
            ("frequency", 3),
            ("face", "NaN"),
            ("face", 100.0),
            ("coupon_pct", "Infinity"),
            ("currency", "USD"),
            ("eom", 1),
            ("roll", "Next"),
            ("issue", "2035-01-01"),
            ("maturity", "2028-02-30"),
            ("unknown", "x"),
        ):
            q = sample()
            q["bond"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                receipt(q)
        for nodes in (
            [],
            [{"date": "2026-01-01", "zero_pct": "2"}],
            [{"date": "2026-12-01", "zero_pct": "3"}] * 2,
            [{"date": "2026-12-01", "zero_pct": "3"}],
        ):
            q = sample()
            q["market"]["curve"] = nodes
            with self.assertRaises(ValueError):
                receipt(q)
        with self.assertRaises(ValueError):
            decode('{"id":1,"id":2}')
