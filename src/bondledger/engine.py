"""Pure valuation entry point and independently replayable result envelope."""

from copy import deepcopy
from decimal import Context, Decimal as D, ROUND_HALF_EVEN, localcontext
from hashlib import sha256
import json

from . import demand
from .market import Market
from .schedule import fraction, payment, periods
from .schema import Bond, fields

MODEL = "ledgerline.fixed/1"
CONTEXT = Context(prec=40, rounding=ROUND_HALF_EVEN)
SHOCKS = (-100, -50, -25, 0, 25, 50, 100)


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest(obj):
    return sha256(canonical(obj).encode()).hexdigest()


def value(bond, market, detail=True):
    if bond.currency != market.currency or market.date < bond.issue:
        raise ValueError("currency mismatch or settlement before issue")
    dirty = accrued = weighted = D(0)
    moves = dict.fromkeys(SHOCKS, D(0))
    ledger = []
    for start, end, ref in periods(bond):
        if not bond.coupon_pct and end != bond.maturity:
            continue
        pay = payment(end, bond.roll, market.holidays)
        if pay <= market.date:
            continue
        frac = fraction(bond.day_count, start, end, ref, end, bond.frequency)
        coupon = bond.coupon_pct * frac
        principal = D(100 if end == bond.maturity else 0)
        if not principal and not coupon:
            continue
        if start < market.date:
            earned = fraction(
                bond.day_count, start, min(end, market.date), ref, end, bond.frequency
            )
            accrued += bond.coupon_pct * earned
        df, years = market.factors(pay)
        pv = (principal + coupon) * df
        dirty += pv
        weighted += years * pv
        if detail:
            shock_unit = (-years / 400).exp()
            for bp in SHOCKS:
                moves[bp] += pv * shock_unit ** (bp // 25)
            ledger.append(
                {
                    "start": str(start),
                    "end": str(end),
                    "reference_start": str(ref),
                    "pay": str(pay),
                    "fraction": str(frac),
                    "coupon": str(coupon),
                    "principal": str(principal),
                    "discount_factor": str(df),
                    "pv": str(pv),
                }
            )
    result = {
        "clean": str(dirty - accrued),
        "accrued": str(accrued),
        "dirty": str(dirty),
        "settlement_value": str(dirty * bond.face / 100),
        "duration": str(weighted / dirty) if dirty else None,
        "dv01": str(weighted / 10000),
    }
    if detail:
        result.update(
            flows=ledger,
            shocks=[{"bp": b, "clean": str(v - accrued)} for b, v in moves.items()],
        )
    return result


def receipt(request):
    fields(request, ("bond", "market"), ("demand",))
    snapshot = deepcopy(request)
    with localcontext(CONTEXT):
        model = value(Bond.parse(snapshot["bond"]), Market(snapshot["market"]))
        model["demand"] = demand.fit(snapshot.get("demand", []))
    envelope = {"model": MODEL, "input": snapshot, "result": model}
    return {**envelope, "sha256": digest(envelope)}


def verify(stored):
    fields(stored, ("model", "input", "result", "sha256"))
    if canonical(receipt(stored["input"])) != canonical(stored):
        raise ValueError("receipt differs from deterministic replay")
    return stored["sha256"]


class BookPricer:
    """A worker-local market snapshot with bounded reuse across a stream of bonds."""

    def __init__(self, market):
        with localcontext(CONTEXT):
            self.market = Market(market)

    def quote(self, obj):
        with localcontext(CONTEXT):
            return value(Bond.parse(obj), self.market, detail=False)
