# Decision log

Method choices for the synthetic credit-risk case study, with the reason for each. The
numbers in `src/pipeline.py` are named constants at the top of the file.

## D1 – Synthetic data instead of real loan data

Real loan-level data with delinquency histories is not public in Sweden. A simulation
makes every rule visible and testable, at the cost that segment risk levels are set by
assumption. The README separates what the simulation sets from what the analysis finds.

## D2 – Portfolio design

- 1,600 loans, three risk segments (Prime 49 %, Near-prime 36 %, Subprime 15 %) and two
  products (personal 72 %, auto 28 %).
- Opening balances uniform between 22,000 and 240,000, read as SEK.
- Base 12-month PD of 1.8 %, 5.5 % and 14.5 % per segment, with loan-level lognormal noise
  (σ = 0.25), clipped to 0.2–60 %. LGD uniform between 25 % and 65 %.
- Fixed seed `990903`, so every run produces the same portfolio.

## D3 – Delinquency transitions

- Every loan is current in January 2025 and moves at most one 30-day bucket per month.
  A one-bucket rule is how real DPD counters behave and makes roll rates interpretable.
- New delinquency: one third of the loan's PD per month, rising by 6 % of that level each
  month, to create a mild deterioration over the year.
- Roll 30→60, roll 60→90 and cure from 30–89 to current depend on the segment (D10).
- Cure and roll use the same uniform draw from opposite ends, so a loan can never both
  cure and roll in the same month.

## D4 – Default definition

90+ DPD is treated as default and is absorbing. This mirrors the 90-days-past-due
backstop in the regulatory default definition, but it is a simulation rule, not a
validated definition.

## D5 – Balances

Current loans amortize 2.2 % of the opening balance per paid installment. Missed
installments are not amortized, a cured loan has paid its arrears, and balances are
frozen at default. Month-end balances are snapshots, so they are never summed across
months.

## D6 – Loss proxy, not IFRS 9

Loss proxy = balance × PD × LGD, with PD = 1 for defaulted (90+) balances and the assumed
12-month PD otherwise. It deliberately leaves out staging, lifetime PD, forward-looking
scenarios and discounting, which a real IFRS 9 ECL needs. The name "loss proxy" (and
"not IFRS 9" on every page) keeps that visible.

## D7 – Exposure-weighted delinquency, account-weighted roll rates

Delinquency rates are weighted by balance, because the business question is how much
money is at risk. Roll rates are counted per account, because they describe behaviour.

## D8 – PD back-test with Wilson intervals

The observed 12-month default rate per segment is compared with the mean assumed PD.
Wilson score intervals are used because default rates are small proportions, where the
normal approximation gives intervals that can go below zero. A PD is called consistent
when it lies inside the 95 % interval; one 12-month window is not enough to recalibrate.

## D9 – One number, three implementations

The key KPIs are computed in Python, re-computed in SQL (`sql/portfolio_analysis.sql`)
and in DAX (Power BI). The tests check that Python and SQL agree; the DAX check is
described in `docs/VALIDATION.md`.

## D10 – Segment-specific roll and cure probabilities

Until December 2026 every segment had the same monthly roll and cure probabilities, so
segment differences in roll rates could not be analyzed. They now differ:

| Per month | Prime | Near-prime | Subprime |
|---|---:|---:|---:|
| Cure, 30–89 DPD → current | 28 % | 19 % | 12 % |
| Roll, 30–59 → 60–89 | 18 % | 25 % | 33 % |
| Roll, 60–89 → 90+ (default) | 22 % | 30 % | 40 % |
| Onset scale (multiplies PD / 3) | 2.14 | 1 | 0.57 |

- **Direction:** borrowers with better credit quality have more capacity to pay arrears,
  so they cure more and roll less. Near-prime keeps the old common rates (25 / 30 / 19 %),
  and Prime and Subprime are set roughly symmetrically around it. The values were chosen
  before any results were computed; they are illustrative, not estimated from real data.
- **No extra random draws:** the probabilities are looked up from the segment, and the
  same uniform draw is compared with them as before. The random stream is unchanged, so
  every Near-prime loan follows exactly the same path as before (tested).
- **Onset scale (added after the first run, a diagnostic fix):** a loan's 12-month default
  probability is roughly the onset probability times the chance that a delinquent loan
  reaches 90+. With the old onset rule (PD / 3 per month), slower roll and faster cure
  pushed the simulated 12-month default rate for Prime down to about half the assumed PD,
  and pushed Subprime up by half (200,000-loan run: 1.0 % vs 1.86 %, 22.2 % vs 15.0 %).
  The assumed PDs would then no longer be the right benchmark for the PD back-test (D8)
  and the loss proxy (D6). Onset is therefore scaled per segment so that each segment's
  simulated default rate equals what it was under the common rates. The scales were found
  by bisection on 200,000 simulated loans (seed 12345) and rounded to two decimals; a
  test checks the result on 60,000 loans with the pipeline seed. Consequence: Prime loans
  fall behind more often than before but mostly catch up again, which is also a common
  pattern in real portfolios (missed direct debits that are paid within the month).
- **Analysis:** cure / stay / roll rates per starting bucket and segment, pooled over all
  month pairs of 2025, with Wilson intervals; one Pearson chi-square test per starting
  bucket (3 segments × 3 outcomes, 4 df), p-value from the closed-form tail for even df so
  the pipeline needs no SciPy (cross-checked against SciPy in the tests). Two tests, so
  the README also states the Holm-adjusted conclusion.
- **Why not loan-clustered intervals:** under the simulation's first-order Markov rules,
  next month's bucket depends only on this month's bucket and the segment, so month
  pairs from the same loan are independent given the bucket and the counts are
  multinomial. Real data would need intervals clustered by loan.
- **Power:** the test's power is simulated at the set probabilities and the observed
  number of month pairs (5,000 draws, fixed seed), because a non-significant result at
  60–89 DPD would otherwise be easy to misread as "no difference".
- **Seed sensitivity:** `src/seed_sensitivity.py` re-runs the simulation with 200 other
  seeds. It showed that which of Near-prime and Subprime carries more of the loss proxy is
  luck of the draw (Near-prime ahead in about half of the seeds, also under the old common
  rates), so the README no longer states it as a finding. The published seed was not
  changed.

