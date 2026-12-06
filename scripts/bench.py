"""Fixed-seed mixed book. Compare market reuse and per-row reconstruction."""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
import platform
import random
from statistics import median
from time import perf_counter_ns

from bondledger.engine import BookPricer, receipt


def percentile(values, p):
    from math import ceil

    return sorted(values)[ceil(len(values) * p) - 1]


def book(n):
    source = json.loads(Path("examples/case-1.json").read_text())
    rng = random.Random(1709)
    rows = []
    for i in range(n):
        bond = dict(
            source["bond"],
            id=f"BENCH-{i}",
            frequency=rng.choice([1, 2, 4]),
            maturity=str(date(2027, 1, 1) + timedelta(days=rng.randrange(3652))),
            coupon_pct=str(rng.randrange(150, 1050) / 100),
            day_count=rng.choice(["ACT/ACT ICMA", "30E/360", "ACT/365F"]),
        )
        rows.append(bond)
    return source["market"], rows


def run(mode, market, rows, rounds):
    rates, latencies = [], []
    for _ in range(rounds):
        cache = BookPricer(market)
        start = perf_counter_ns()
        for row in rows:
            tick = perf_counter_ns()
            if mode == "fresh":
                BookPricer(market).quote(row)
            elif mode == "book":
                cache.quote(row)
            else:
                receipt({"bond": row, "market": market})
            latencies.append((perf_counter_ns() - tick) / 1000)
        elapsed = (perf_counter_ns() - start) / 1e9
        rates.append(len(rows) / elapsed)
    return {
        "mode": mode,
        "rows_per_round": len(rows),
        "rounds": rounds,
        "median_quotes_s": round(median(rates), 1),
        "round_rates": [round(v, 1) for v in rates],
        "p50_us": round(median(latencies), 1),
        "p95_us": round(percentile(latencies, 0.95), 1),
        "p99_us": round(percentile(latencies, 0.99), 1),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=500)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if min(args.rows, args.rounds) < 1:
        parser.error("positive counts required")
    market, rows = book(args.rows)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "seed": 1709,
                "results": [
                    run(m, market, rows, args.rounds)
                    for m in ("fresh", "book", "receipt")
                ],
            },
            indent=2,
        )
    )
