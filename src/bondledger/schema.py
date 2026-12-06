"""Validation at the input boundary. Financial decimals travel as strings."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import json
import re


def unique_object(pairs):
    obj = {}
    for k, value in pairs:
        if k in obj:
            raise ValueError(f"duplicate key: {k}")
        obj[k] = value
    return obj


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(
            f"missing fields {sorted(missing)}, unknown fields {sorted(extra)}"
        )


def decimal_value(raw, name, low, high):
    if not isinstance(raw, str) or not re.fullmatch(r"-?\d{1,16}(\.\d{1,12})?", raw):
        raise ValueError(
            f"{name} must be a decimal string with at most 12 fractional digits"
        )
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"invalid {name}") from exc
    if not low <= value <= high:
        raise ValueError(f"{name} outside [{low}, {high}]")
    return value


def iso(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise ValueError("expected an ISO date (YYYY-MM-DD)")
    dt = date.fromisoformat(raw)
    if not 1900 <= dt.year <= 2200:
        raise ValueError("date outside supported years 1900–2200")
    return dt


def label(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 96:
        raise ValueError(f"invalid {name}")
    return value


def currency(value):
    if not isinstance(value, str) or not re.fullmatch("[A-Z]{3}", value):
        raise ValueError("expected a three-letter currency")
    return value


@dataclass(frozen=True)
class Bond:
    id: str
    name: str
    currency: str
    face: Decimal
    coupon_pct: Decimal
    issue: date
    maturity: date
    frequency: int
    day_count: str
    roll: str
    eom: bool

    @classmethod
    def parse(cls, obj):
        fields(obj, cls.__annotations__)
        issue, maturity = iso(obj["issue"]), iso(obj["maturity"])
        if not issue < maturity or (maturity - issue).days > 36525:
            raise ValueError("term must be positive and at most 100 years")
        freq = obj["frequency"]
        if type(freq) is not int or freq not in (1, 2, 4, 12):
            raise ValueError("frequency must be 1, 2, 4 or 12")
        if obj["day_count"] not in ("ACT/ACT ICMA", "ACT/365F", "30E/360"):
            raise ValueError("unsupported day count")
        if (
            obj["roll"] not in ("Following", "Unadjusted")
            or type(obj["eom"]) is not bool
        ):
            raise ValueError("invalid payment roll or end-of-month flag")
        return cls(
            label(obj["id"], "instrument id"),
            label(obj["name"], "name"),
            currency(obj["currency"]),
            decimal_value(obj["face"], "face", Decimal(".000001"), 10**15),
            decimal_value(obj["coupon_pct"], "coupon_pct", 0, 100),
            issue,
            maturity,
            freq,
            obj["day_count"],
            obj["roll"],
            obj["eom"],
        )
