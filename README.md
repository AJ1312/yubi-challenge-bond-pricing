# Ledgerline

A fixed-income valuation desk for **Yubi Problem 1 — High-Precision Bond Pricing Engine**.

A trader sees a clean price. A reviewer can download the same quote and reconstruct every payment behind it. Each receipt contains the original term sheet, dated market curve, holiday calendar, optional demand observations, model version, cash flows, risk figures and a SHA-256 fingerprint. Replay computes the valuation again and compares the entire envelope. A hash establishes consistency with the supplied inputs. Authenticating who supplied a curve would require signed market snapshots.

## A quote in three numbers

On 15 June 2026, a buyer of the sample Averi Infrastructure bond is entitled to 11 future payments. For every ₹100 of face value, those payments are worth **₹104.1327** at settlement (the dirty price). The seller has earned **₹1.5055** in interest since the last coupon date. Subtracting that interest gives the quoted **clean price of ₹102.6272**. The buyer pays the dirty price. Open the cash-flow schedule to see how each payment contributes. [Sample term sheet and market curve](examples/case-1.json)

## Run the evaluation

From the directory containing this README, run:

```sh
make container
```

Requires Docker and Make. The image pins CPython 3.12.14 by digest, runs as a non-root user, and has zero third-party runtime dependencies. The first build downloads the base image. The command runs the test suite, prices three synthetic instruments, replays each receipt, then exits. With CPython 3.12.14 already installed, `make run` runs the same evaluation offline.

Expected clean prices per 100 face at the example settlement date:

| Instrument | Clean | Remaining payments |
| --- | ---: | ---: |
| Averi Infrastructure 7.25% | 102.62720 | 11 |
| Northline Energy 6.80% | 101.10447 | 11 |
| Kestrel Finance zero coupon | 64.68845 | 1 |

## Use the desk

Run `make desk` and open **http://127.0.0.1:3000**. With the evaluation image built, the equivalent command is:

```sh
docker run --rm -p 127.0.0.1:3000:3000 ledgerline python -m bondledger serve --host 0.0.0.0
```

1. Choose Averi and inspect the cash-flow ledger. Each row gives its actual payment date, coupon, redemption, discount factor and present value.
2. Open **Rate shocks** to see full repricing under seven parallel curve shifts. Open **Demand** to inspect the separate fit to price and quantity observations.
3. Edit a term or market input and apply it. Validation errors keep the last valid quote. Each example starts with its own copy of the snapshot.
4. Export the receipt. Refresh the page and use **Verify receipt** to replay the saved quote even after local edits have been cleared.

### CLI and HTTP

```sh
export PYTHONPATH=src
python3 -m bondledger price examples/case-1.json > receipt.json
python3 -m bondledger verify receipt.json
python3 -m bondledger book examples/market.json examples/book.jsonl
curl -sS http://127.0.0.1:3000/api/price \
  -H 'Content-Type: application/json' --data-binary @examples/case-1.json
```

`price` and `POST /api/price` accept the same object. `POST /api/verify` accepts an exported receipt. Invalid inputs return HTTP 422 or a nonzero CLI status. The book command reads one bond per line, or standard input with `-`, shares one curve across the stream, and emits one numbered result or error for each row. Any failed row makes the final exit code nonzero.

## Input contract

Start with [a complete request](examples/case-1.json). Unknown fields and duplicate JSON object keys are rejected at the Python input boundary.

| Input | Meaning |
| --- | --- |
| Bond | ID, name, three-letter currency, positive face amount, annual coupon in percentage points, issue and maturity dates. Face and rates are decimal strings. |
| Schedule | Frequency 1, 2, 4 or 12 per year. Roll is `Following` or `Unadjusted`. A maturity on the last day of its month anchors all dates to month-end when `eom` is true. An off-cycle issue creates a short first period. |
| Coupon basis | `ACT/ACT ICMA` uses the nominal reference period, `ACT/365F` uses actual days over 365, and `30E/360` clips day 31 to 30 at each endpoint. |
| Market | Settlement equals `as_of`. Supply strictly increasing dated continuous zero rates in percent and an explicit holiday list. Following skips Saturdays, Sundays and supplied holidays. The last curve node must cover every outstanding payment. |
| Demand | Optional list of positive decimal-string prices and quantities. Three observations and price variation are required for a slope. Constant quantity produces a zero slope and an undefined R². |

Supported dates span 1900–2200, with a maximum term of 100 years. Market inputs allow negative rates down to −25%. Explicit validation limits and decimal precision are in [schema.py](src/bondledger/schema.py). The samples are fictional INR term sheets and illustrative calendars.

## Pricing contract

- Generate contractual dates backward from maturity, always using the original anchor. Roll payment dates afterward. A buyer receives payments strictly after settlement.
- Per 100 face, coupon equals annual coupon percentage times the accrual fraction. Return 100 principal once at redemption. Accrued interest sums the earned share of unpaid coupons. Under the supported delayed-payment convention, a completed unpaid period stays fully accrued until payment.
- For a curve pillar at time *t*, log discount equals *−rt* with *r* in decimal units and ACT/365F time. Include the settlement anchor with discount factor 1. Interpolate log discounts, exponentiate, multiply each cash flow by its factor, and sum in chronological order.
- Dirty price is the sum of discounted payments. Clean price equals dirty less accrued. Settlement value equals dirty times face divided by 100. After final payment the prices are zero and duration is undefined.
- For a parallel change to continuous rates, dollar duration per 100 equals the sum of *t × PV*. Dividing by dirty gives effective duration in years. Multiplying dollar duration by 0.0001 gives first-order DV01 per 100. Each scenario independently applies the exponential shift to all cash flows.
- Demand elasticity is the slope in an ordinary least-squares fit of log quantity on log price with an intercept. It measures association in the supplied observations. Causal interpretation requires an identified demand study.
- The calculation uses a 40-significant-digit decimal context and half-even rounding. Receipts retain calculation precision. The browser rounds values for display.

## Architecture and extension points

| Location | Responsibility |
| --- | --- |
| `src/bondledger/schema.py` | Parse and validate the financial contract |
| `schedule.py` | Coupon periods, reference periods, day counts and payment rolls |
| `market.py` | Validated market snapshot, pillar search and a bounded 4,096-date discount cache |
| `engine.py`, `demand.py` | Valuation, risk, demand fit, book pricing, receipt and replay |
| `server.py`, `web/`, `__main__.py` | HTTP, browser and CLI adapters over the same calculation |
| `examples/`, `tests/`, `scripts/` | Synthetic inputs, invariant suite, independent reference cases and benchmark runners |

`make test` runs financial, validation, concurrency, CLI and HTTP tests. `make bench` runs the 500-row benchmark. See [the implementation plan](docs/IMPLEMENTATION.md) for acceptance criteria, scale measurements and extension sequencing. See [the technical report](SUBMISSION.md) for the assignment write-up.

### References

QuantLib's separation of discounting and settlement entitlement informed the valuation boundary. Four reference cases generated with QuantLib 1.40 check clean price, dirty price, accrued interest, payment dates and amounts. They cover a regular bond, a short first coupon spanning leap day, a final payment delayed by a weekend and holiday, and settlement on a coupon date. The optional generator is `scripts/quantlib_reference.py`. QuantLib is unnecessary for normal execution. [QuantLib discounting bond engine](https://github.com/lballabio/QuantLib/blob/master/ql/pricingengines/bond/discountingbondengine.cpp)

The day-count implementation follows the published ICMA, ACT/365F and European 30/360 descriptions. [OpenGamma Strata day counts](https://strata.opengamma.io/day_counts/)

### Submission handoff

The [submission report](SUBMISSION.md) identifies the candidate and links to the tested code revision. The tag `submission-v1` points to that revision. Run `git rev-parse 'submission-v1^{commit}'` to obtain the full SHA for the coordinator. A subsequent report-only commit records that SHA in plain text on GitHub.

If you downloaded the source ZIP, extract it and run `git clone ledgerline.bundle my-ledgerline` to recover the repository and its submission tag.
