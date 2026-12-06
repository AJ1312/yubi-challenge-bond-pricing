"""One settlement snapshot per book. Cache only dates actually requested."""

from bisect import bisect_left
from decimal import Decimal as D
from functools import lru_cache

from .schema import fields, iso, decimal_value, currency


class Market:
    def __init__(self, data):
        fields(data, ("as_of", "currency", "curve", "holidays"))
        self.date = iso(data["as_of"])
        self.currency = currency(data["currency"])
        holidays = data["holidays"]
        if not isinstance(holidays, list) or len(holidays) > 4096:
            raise ValueError("holidays must be a list of up to 4096 dates")
        self.holidays = frozenset(map(iso, holidays))
        self.days = [0]
        self.log_factors = [D(0)]
        nodes = data["curve"]
        if not isinstance(nodes, list) or not 1 <= len(nodes) <= 512:
            raise ValueError("curve requires 1–512 nodes")
        for node in nodes:
            fields(node, ("date", "zero_pct"))
            days = (iso(node["date"]) - self.date).days
            if days <= self.days[-1]:
                raise ValueError("curve dates must be increasing and after settlement")
            rate = decimal_value(node["zero_pct"], "zero_pct", -25, 100)
            self.days.append(days)
            self.log_factors.append(-rate * days / 36500)
        self.factors = lru_cache(maxsize=4096)(self._factors)

    def _factors(self, pay):
        days = (pay - self.date).days
        i = bisect_left(self.days, days)
        if days <= 0 or i == len(self.days):
            raise ValueError(f"payment {pay} outside settlement curve coverage")
        left, right = self.days[i - 1 : i + 1]
        weight = D(days - left) / (right - left)
        a, b = self.log_factors[i - 1 : i + 1]
        time = D(days) / 365
        return (a + weight * (b - a)).exp(), time
