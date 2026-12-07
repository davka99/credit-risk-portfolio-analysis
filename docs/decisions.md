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
- Origination month uniform over January 2023 to December 2024 (24 months, eight
  quarterly vintages of about 200 loans). Each loan is followed from origination to
  December 2025, so the youngest vintage has 12 months on book and the oldest 33–35.
  Until 2026-12 all loans were originated within six months of each other and observed
  for 12 months, which made vintage analysis meaningless (issue #9).
- No originations in 2025: the 2025 review follows a closed book. This keeps a full
  12-month panel per loan in the review data, the Power BI model and the DAX
  reconciliation unchanged, at the cost that new-business volume is not modelled.
- Opening balances uniform between 22,000 and 240,000, read as SEK.
- Base 12-month PD of 1.8 %, 5.5 % and 14.5 % per segment, with loan-level lognormal noise
  (σ = 0.25), clipped to 0.2–60 %. LGD uniform between 25 % and 65 %.
- Fixed seed `990903`, so every run produces the same portfolio.

## D3 – Delinquency transitions

- Every loan is current in its origination month, the first installment is due one month
  later, and DPD moves at most one 30-day bucket per month. A one-bucket rule is how real
  DPD counters behave and makes roll rates interpretable.
- New delinquency: one third of the loan's PD per month. From January 2025 the rate rises
  by 6 % of that level each calendar month (up to +66 % in December), to create a mild
  deterioration over the review year. The rise depends on the calendar month, not on the
  loan's age, so it reaches every vintage at the same time. 2023–2024 are a stable
  environment, so the 2025 transition rules are the same as before the history was added.
- Roll 30→60: 25 %, roll 60→90: 30 %, cure from 30–89 to current: 19 % per month. The
  same rates apply in every segment, so the analysis cannot find segment differences in
  roll rates (README, Limitations).
- Cure and roll use the same uniform draw from opposite ends, so a loan can never both
  cure and roll in the same month.

## D4 – Default definition

90+ DPD is treated as default and is absorbing. This mirrors the 90-days-past-due
backstop in the regulatory default definition, but it is a simulation rule, not a
validated definition. There are no write-offs: defaulted loans stay in the book with a
frozen balance. With a three-year history this makes the 90+ share and the defaulted part
of the loss proxy larger than at a real lender, which would charge off or sell defaulted
loans. A write-off rule is left out to keep one simple, testable default rule.

## D5 – Balances

Current loans amortize 2.2 % of the opening (origination) balance per paid installment;
installments due at a month-end equal the months on book. Missed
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
Population: loans current (0 DPD) at the end of December 2024; outcome: 90+ DPD at any
month-end in January–December 2025. Loans already delinquent or in default at the start
are left out, as before the history was added (then every loan was current at the
start), because the assumed PD describes a current loan.
Wilson score intervals are used because default rates are small proportions, where the
normal approximation gives intervals that can go below zero. A PD is called consistent
when it lies inside the 95 % interval; one 12-month window is not enough to recalibrate.

## D9 – One number, three implementations

The key KPIs are computed in Python, re-computed in SQL (`sql/portfolio_analysis.sql`)
and in DAX (Power BI). The tests check that Python and SQL agree; the DAX check is
described in `docs/VALIDATION.md`.

## D10 – Vintage analysis

- **Vintage** = calendar quarter of origination. Quarters, not months, because about 67
  loans per month would make every curve noise.
- **Curve** = cumulative share of the vintage's loans that have reached 90+ DPD by each
  month on book (account-weighted, like roll rates, because it describes behaviour).
- **Complete follow-up only.** A vintage is shown up to the last month on book at which
  every one of its loans is observed. Loans within a quarter are originated up to two
  months apart, so the oldest loans in a quarter have up to two more months than the
  curve shows. This avoids mixing loans with different follow-up, which would need a
  survival estimator with censoring.
- **Comparison at a fixed age.** Vintages are compared at 12 months on book, the age every
  vintage has reached, with Wilson intervals. One Pearson chi-square test of equal rates
  across all eight vintages replaces 28 pairwise comparisons. The p-value uses the closed
  form for integer degrees of freedom, so the pipeline needs no SciPy; the tests check it
  against SciPy reference values.
- **Power.** With about 200 loans per vintage and a 4.4 % average rate, a single vintage
  needs a 12-month rate of about 9.3 % to be detected against the other seven with 80 %
  power at the 5 % level (two-proportion z-test, computed once with SciPy; see
  `docs/VALIDATION.md`). Differences between the observed vintages are far smaller.
- **Mix check.** The comparison table carries each vintage's mean assumed PD and Subprime
  share, so a high vintage can be checked against its risk mix before it is called worse.
- **Calendar exposure.** The table also shows how much of each vintage's first 12 months
  fell in 2025, because a vintage curve mixes age, vintage quality and calendar effects.
