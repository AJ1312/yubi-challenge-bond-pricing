"""Contractual dates are maturity-anchored. Payment adjustments never move accrual dates."""

from calendar import monthrange
from functools import lru_cache
from datetime import date, timedelta
from decimal import Decimal as D


@lru_cache(maxsize=4096)
def month_end(year, month):
    return monthrange(year, month)[1]


def anchor(maturity, offset_months, eom):
    months = maturity.year * 12 + maturity.month - 1 - offset_months
    year, month0 = divmod(months, 12)
    last = month_end(year, month0 + 1)
    use_last = eom and maturity.day == month_end(maturity.year, maturity.month)
    return date(year, month0 + 1, last if use_last else min(maturity.day, last))


def periods(bond):
    reverse = []
    end = bond.maturity
    step = 12 // bond.frequency
    for i in range(1, 1203):
        ref = anchor(bond.maturity, i * step, bond.eom)
        start = max(ref, bond.issue)
        reverse.append((start, end, ref))
        if start == bond.issue:
            return reversed(reverse)
        end = start
    raise ValueError("schedule exceeds 1201 periods")


def fraction(basis, start, until, ref, end, freq):
    if basis == "30E/360":
        count = (until.year - start.year) * 360 + (until.month - start.month) * 30
        return D(count + min(until.day, 30) - min(start.day, 30)) / 360
    actual = D((until - start).days)
    if basis == "ACT/365F":
        return actual / 365
    return actual / (freq * (end - ref).days)


def payment(end, roll, holidays):
    if roll == "Following":
        while end.weekday() >= 5 or end in holidays:
            end += timedelta(days=1)
    return end
