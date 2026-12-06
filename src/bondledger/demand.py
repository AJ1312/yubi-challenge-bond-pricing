"""Descriptive constant-elasticity fit to supplied price/quantity observations."""

from decimal import Decimal as D
from .schema import decimal_value, fields


def fit(observations):
    if not isinstance(observations, list) or len(observations) > 2048:
        raise ValueError("expected at most 2048 demand observations")
    pairs = []
    for row in observations:
        fields(row, ("price", "quantity"))
        pairs.append(
            tuple(
                decimal_value(row[k], k, D("1e-12"), 10**15).ln()
                for k in ("price", "quantity")
            )
        )
    n = len(pairs)
    if n < 3:
        return {"count": n, "status": "At least three observations required"}
    xbar, ybar = (sum(col) / n for col in zip(*pairs))
    xx = sum((x - xbar) ** 2 for x, y in pairs)
    if all(x == pairs[0][0] for x, y in pairs):
        return {"count": n, "status": "Price has no variation"}
    yy = sum((y - ybar) ** 2 for x, y in pairs)
    xy = sum((x - xbar) * (y - ybar) for x, y in pairs)
    constant = all(y == pairs[0][1] for x, y in pairs)
    return {
        "count": n,
        "status": "Estimated",
        "elasticity": str(D(0) if constant else xy / xx),
        "r_squared": None if constant else str(min(D(1), xy**2 / (xx * yy))),
    }
