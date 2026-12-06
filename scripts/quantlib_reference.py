"""Optional oracle fixture generator. Run with QuantLib 1.40 on PYTHONPATH."""

import json
from pathlib import Path
import QuantLib as ql

if ql.__version__ != "1.40":
    raise SystemExit("requires QuantLib 1.40")
asof = ql.Date(15, 6, 2026)
ql.Settings.instance().evaluationDate = asof
cal = ql.NullCalendar()
issue = ql.Date(30, 9, 2024)
end = ql.Date(30, 9, 2031)
schedule = ql.Schedule(
    issue,
    end,
    ql.Period(ql.Semiannual),
    cal,
    ql.Unadjusted,
    ql.Unadjusted,
    ql.DateGeneration.Backward,
    True,
)
rate = ql.FlatForward(asof, 0.065, ql.Actual365Fixed(), ql.Continuous)
bond = ql.FixedRateBond(
    0,
    100,
    schedule,
    [0.0725],
    ql.ActualActual(ql.ActualActual.ISMA, schedule),
    ql.Unadjusted,
    100,
    issue,
)
bond.setPricingEngine(ql.DiscountingBondEngine(ql.YieldTermStructureHandle(rate)))
request = json.loads(Path("examples/case-1.json").read_text())
request["bond"]["roll"] = "Unadjusted"
request["market"]["curve"] = [{"date": "2036-06-15", "zero_pct": "6.5"}]
print(
    json.dumps(
        {
            "source": "QuantLib 1.40 / DiscountingBondEngine",
            "input": request,
            "clean": bond.cleanPrice(),
            "dirty": bond.dirtyPrice(),
            "accrued": bond.accruedAmount(),
        },
        indent=2,
    )
)
