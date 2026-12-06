"""Regenerate tests/quantlib-1.40.json with QuantLib 1.40 on PYTHONPATH."""

import json
from collections import defaultdict
from pathlib import Path

import QuantLib as ql


def reference(case, *, issue, maturity, settlement, roll="Unadjusted", holidays=()):
    request = json.loads(Path("examples/case-1.json").read_text())
    request.pop("demand")
    terms = request["bond"]
    terms.update(issue=issue, maturity=maturity, roll=roll)
    request["market"].update(
        as_of=settlement,
        holidays=list(holidays),
        curve=[{"date": "2036-06-15", "zero_pct": "6.5"}],
    )

    asof = ql.DateParser.parseISO(settlement)
    ql.Settings.instance().evaluationDate = asof
    issue_date = ql.DateParser.parseISO(issue)
    schedule = ql.Schedule(
        issue_date,
        ql.DateParser.parseISO(maturity),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        True,
    )
    calendar = ql.BespokeCalendar(case)
    calendar.addWeekend(ql.Saturday)
    calendar.addWeekend(ql.Sunday)
    for holiday in holidays:
        calendar.addHoliday(ql.DateParser.parseISO(holiday))
    bond = ql.FixedRateBond(
        0,
        100,
        schedule,
        [float(terms["coupon_pct"]) / 100],
        ql.ActualActual(ql.ActualActual.ISMA, schedule),
        ql.Following if roll == "Following" else ql.Unadjusted,
        100,
        issue_date,
        calendar,
    )
    curve = ql.FlatForward(asof, 0.065, ql.Actual365Fixed(), ql.Continuous)
    # Set settlement explicitly, including when the test date is a holiday.
    clean = ql.BondFunctions.cleanPrice(bond, curve, asof)
    dirty = ql.CashFlows.npv(
        bond.cashflows(), ql.YieldTermStructureHandle(curve), False, asof, asof
    )
    amounts = defaultdict(float)
    for flow in bond.cashflows():
        if flow.date() > asof:
            amounts[flow.date().ISO()] += flow.amount()
    return {
        "case": case,
        "input": request,
        "clean": clean,
        "dirty": dirty,
        "accrued": bond.accruedAmount(asof),
        "payments": dict(amounts),
    }


if __name__ == "__main__":
    if ql.__version__ != "1.40":
        raise SystemExit("requires QuantLib 1.40")
    cases = [
        reference(
            "regular",
            issue="2024-09-30",
            maturity="2031-09-30",
            settlement="2026-06-15",
        ),
        reference(
            "short first coupon over leap day",
            issue="2024-02-10",
            maturity="2025-09-30",
            settlement="2024-03-01",
        ),
        reference(
            "holiday-delayed final payment",
            issue="2023-06-30",
            maturity="2024-06-30",
            settlement="2024-07-01",
            roll="Following",
            holidays=["2024-07-01"],
        ),
        reference(
            "settlement on coupon date",
            issue="2024-03-31",
            maturity="2027-03-31",
            settlement="2026-09-30",
        ),
    ]
    print(json.dumps({"source": "QuantLib 1.40", "cases": cases}, indent=2))
