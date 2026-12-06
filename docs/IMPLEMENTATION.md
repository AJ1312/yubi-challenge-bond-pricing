# Engineering plan

## Product decision

Problem 1 rewards correctness that a reviewer can check from first principles. Ledgerline uses one auditable path from financial inputs to price. A receipt can answer which coupon changed, which date rolled, and how much each outstanding payment contributes. It contains enough information for a second machine to repeat the quote offline.

## Implementation sequence and acceptance

| Stage | Delivered | How to evaluate it |
| --- | --- | --- |
| 1. Define the contract | Typed bond and bounded, dated curve schema. Decimal strings preserve source precision. | Change a frequency to 3, repeat a curve date or leave the last payment uncovered. The request must fail with an explanation. |
| 2. Establish cash-flow ownership | Maturity-anchored schedules, short first stub, selectable end-of-month behavior, supplied holidays and settlement rules. | Inspect the leap-year and delayed final coupon fixtures. The payment date can move while the coupon fraction stays fixed. |
| 3. Price and reconcile | Discounted ledger, settlement amount, accrued, duration, DV01 and shocks. | Sum the ledger, compare the four independent QuantLib cases, then check DV01 against a central difference. |
| 4. Preserve evidence | Versioned canonical receipt and deterministic replay. | Export, edit one field and verify. The verifier must reject it even when the altered field is a descriptive bond name. |
| 5. Support user workflows | Shared calculation behind a browser desk, API and streaming CLI. Observed demand has its own model. | Change terms, reprice, verify a saved quote, then feed a bad record between two valid book records. |
| 6. Establish performance | Bounded per-snapshot cache, quote-only batch mode and reproducible benchmark. | Run the same seeded workload against fresh and reused snapshots. Compare equivalent outputs before comparing throughput. |

## Measurement

`python3 scripts/bench.py` with `PYTHONPATH=src` constructs a seeded mix of maturities, coupons, frequencies and day counts. Each round starts with a fresh cache. Every row is priced. Latency is wall time inside the row loop, including validation. The receipt path includes shock valuation, canonical encoding and hashing. The timed loop excludes file I/O, HTTP and the optional demand regression. Reported throughput is the median of the per-round rates. Latency percentiles pool all rows. Host scheduling can change these numbers.

Raw results include every round for [500 instruments](benchmark-500.json) and [5,000 instruments](benchmark-5000.json). Run the larger workload with `PYTHONPATH=src python3 scripts/bench.py --rows 5000 --rounds 3`. Both sizes use the same ten-year maturity window. The larger batch reuses more payment dates. A book spanning currencies and unrelated market snapshots can have a lower hit rate.

## Extension sequence

1. **Calendars and long stubs.** Introduce versioned holiday providers and an explicit first/last regular coupon date. Represent long periods as nominal ICMA subperiods. Add independent fixtures for a long first coupon crossing February, a long last coupon and holiday overrides before admitting those terms.
2. **Market ingestion.** Keep the current input contract downstream of a feed adapter. Persist source, observation time, currency and signed snapshot digest together. Verify provenance before promoting a snapshot. The current desk accepts supplied data and runs locally.
3. **Throughput under diverse dates.** Benchmark cache-hit distribution and schedule-generation cost on a representative book. Partition by market snapshot across worker processes, preserve input row identifiers, and compare every optimized quote with scalar results. Test cold dates and mixed calendars before committing to a latency objective.
4. **Additional instruments.** Add amortization as a principal schedule with conservation tests. Floating coupons need fixing dates and a projection curve. Callable bonds need an exercise model. Each change requires a new model version and archived replay support for the old version.

## Defense exercise

Move settlement onto a payment date. The buyer loses that cash flow, accrued for it clears, and redemption is paid once. Then move the contractual final date onto a Sunday and add a Monday holiday. The payment moves to Tuesday while the coupon accrual still ends on Sunday. This single experiment exposes the distinction between contract dates, payment entitlement and discount time.

## Browser acceptance

With the desk running locally, the optional `scripts/check_desk.py` exercises term editing, rejected inputs, market edits, demand edits, receipt export, replay, tamper rejection and a 375-pixel mobile viewport in Chromium. Verification here used Playwright 1.62.0 and the environment's Chromium. To repeat with that Python package installed, run `CHROMIUM_PATH=/path/to/chromium python3 scripts/check_desk.py`. The normal evaluation suite requires only the Python standard library.
