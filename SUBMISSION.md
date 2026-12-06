# Problem 1 — High-Precision Bond Pricing Engine

**Candidate Name** — [Full name]  
**Institution & Roll Identifier** — [College | Roll number]  
**GitHub Repository Link** — [Candidate repository URL]  
**Target Commit Hash** — `$Format:%H$`

## 1. Problem definition

Given a fixed-rate bullet bond and a dated market snapshot, determine what the buyer owes, which cash flows they receive, and how the price responds to rate changes. A second reviewer should be able to reproduce the quote and evaluate observed price elasticity of demand.

## 2. Solution approach and use case

1. Load a term sheet, settlement date, zero curve and calendar.
2. Inspect the clean quote and the accrued interest included in settlement value.
3. Change a market pillar or contractual term and inspect the resulting cash flows and rate shocks.
4. Export the pricing receipt. Replay recalculates every result and checks the entire envelope.

A bounded batch path omits receipt construction when a caller needs prices and sensitivities for a book.

## 3. User interface design

The desk puts clean price beside the actual input curve. Cash flows expose coupon, redemption, discount factor and present value. Separate tabs show parallel rate shocks and observed demand. Invalid edits preserve the previous valuation. A CLI accepts the same inputs for automated evaluation.

## 4. System architecture and technical approach

Schedules roll backward from maturity. Unadjusted boundaries drive coupon accrual, while adjusted payment dates determine entitlement and discount time. The engine supports short first stubs, end-of-month rolls, ICMA, ACT/365F and European 30/360.

At time *t*, a continuously compounded zero rate *r* gives log discount *−rt*. Binary search locates two pillars for interpolation. Dirty price sums discounted payments per 100 face. Clean price subtracts accrued. Parallel DV01 equals 0.0001 times the sum of time-weighted present values. Demand elasticity is the fitted log-quantity versus log-price slope.

The shared core uses 40-digit decimal arithmetic. Each book worker owns a bounded payment-date cache. Canonical JSON, model version and SHA-256 make receipt comparison portable.

## 5. Invariants, concurrency and edge conditions

Each outstanding redemption appears once. Settlement-day flows are excluded. Tests reconcile cash-flow PVs, accrued, dirty and settlement value. They cover leap-day stubs, negative rates, delayed final payments, expired bonds, invalid curves, tampering and concurrent replay. Seeded randomized cases check shock monotonicity and batch parity. An independent QuantLib 1.40 fixture checks clean, dirty and accrued within 1e−11 per 100 on a matched convention set.

## 6. Empirical benchmarks and performance metrics

CPython 3.12.14, Linux x86-64, AMD EPYC 7763, two-CPU quota, 8 GiB limit, one pricing process. Seed 1709 generates distinct bonds with six common curve pillars, mixed day counts and annual, semiannual or quarterly coupons. Five rounds of 500 rows yielded median throughput of 6,137 book quotes/s versus 2,815 with a fresh market per row. Book p50/p95/p99 were 93/529/932 μs. Detailed receipts reached 1,416/s. Timing excludes transport and file I/O. Raw rounds and reproduction commands accompany the source.

## 7. Trade-offs and scalability limits

Three rounds of 5,000 rows reached 11,626 book quotes/s on the same maturity range. More rows reuse the same dates. A separate profile spent 0.33 of 1.25 seconds in schedule construction. Repeated instruments could cache contractual schedules. Independent snapshots can shard across processes. Full receipts incur additional per-flow arithmetic and serialization. Long stubs, callable structures and live feed ingestion require explicit model extensions.

## 8. AI assistance audit log

OpenAI Codex (GPT-6) assisted with design, implementation, reference research, tests and documentation. Its first receipt included four scheduled entries for a zero-coupon test bond. The price was correct, but the payment count was wrong. A closed-form regression test exposed the discrepancy. Filtering empty coupon payments retained the single redemption and its analytical price.
