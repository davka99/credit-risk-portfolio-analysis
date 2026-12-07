# Validation and reference figures

## Python tests

Run `python -B -m pytest -q -p no:cacheprovider` from the project root after installing `requirements.txt`. The suite (69 tests, 2026-12-07) checks:

- **Simulation rules,** over the full history from origination: current at origination, at most one DPD bucket per month, absorbing default at 90+, origination balance equals opening balance, no amortization on missed installments, frozen balances in default.
- **Calculations:** the loss proxy (PD = 1 at 90+ DPD), the PD back-test and its Wilson interval, the vintage curves (known-answer case, complete follow-up only), the chi-square test against SciPy reference values, and that the SQL queries return the same results as Python.
- **Data contracts:** unique keys, valid DPD values, non-negative balances, 12 months per loan in the review data, a gap-free history from origination, and review data identical to the 2025 part of the history.
- **Reference values:** monthly and segment KPIs against `reference/`, and the December figures below.
- **Report structure:** Power BI page and visual definitions.

The tests do not run DAX in a Power BI engine.

## Reference values, December 2025

| DPD bucket | Exposure | Exposure share |
|---|---:|---:|
| 0 DPD | 83,800,060.08 | 78.8830% |
| 30–59 | 5,285,010.01 | 4.9749% |
| 60–89 | 2,427,779.06 | 2.2853% |
| 90+ | 14,720,557.00 | 13.8568% |
| Total | 106,233,406.15 | 100.0000% |

These values changed on 2026-12-07 when the simulation was extended to originations in 2023–2024 (issue #9). Previous values: total 153,289,496.87, 30+ rate 11.76%, 90+ rate 5.34%.

Four decimal places are retained for reference; programmatic comparisons use unrounded values.

## Power BI Desktop check, previous data version

Checked on 2026-11-10 after refreshing the model on the data before the origination history was added (all loans originated July–December 2024). For December 2025, the report showed the same values as Python. **Not yet repeated on the current data.** The current Python values for the same measures are: exposure 106.23 million, 30+ 21.12%, 90+ 13.86%, 30+ change vs November +1.07 pp, 30+ by segment Prime 11.18% · Near-prime 24.97% · Subprime 46.84%, delinquent exposure 5.29 / 2.43 / 14.72 million, loss proxy 8.66 million.

Values on the previous data version:

| Measure | Value |
|---|---:|
| Portfolio exposure | 153.29 million |
| 30+ DPD rate | 11.76% |
| 90+ DPD rate | 5.34% |
| 30+ change vs November | −0.06 pp |
| 30+ DPD rate by segment | Prime 3.90% · Near-prime 15.40% · Subprime 32.02% |
| Delinquent exposure 30–59 / 60–89 / 90+ | 6.32 / 3.52 / 8.18 million |
| Loss proxy | 6.72 million |

## Full DAX reconciliation

1. Configure `DataFolderPath`, refresh and run `powerbi/reconciliation/monthly.dax` and `month_segment.dax` in Power BI Desktop's DAX query view.
2. Copy each complete result grid with headers to UTF-8 tab-separated files outside version control.
3. Run `python -B -m src.reconciliation --monthly PATH_TO_MONTHLY.tsv --month-segment PATH_TO_MONTH_SEGMENT.tsv`.

The comparator checks 12 monthly and 36 month–segment rows with four measures each (192 values); absolute tolerances are 0.01 for amounts and 1e-8 for rates. An empty 90+ result is accepted only for a month–segment with positive exposure, no 90+ observations and three matching remaining metrics.

This full reconciliation passed on an earlier version of the data. It has not yet been repeated on the current data.

## Verification log, vintage analysis (2026-12-07)

| Check | Result | Comment |
|---|---|---|
| Vintage default rate at 12 months, pandas vs SQL (query 5) | OK, 8/8 vintages identical (loans, defaults, rate) | Independent logic: cumulative maximum per loan in pandas, `MAX` over `months_on_book <= 12` in SQL |
| PD back-test, pandas vs SQL (query 4) | OK, 3/3 segments identical | Population 1,455 loans current at the end of December 2024 |
| Chi-square across vintages, own closed form vs `scipy.stats.chi2_contingency` (no continuity correction) | OK, χ² = 10.8296 and p = 0.14623 in both | SciPy is not a pipeline dependency; reference values are fixed in the tests |
| Known-answer tests | OK | Hand-built vintage case with a censored loan, Wilson (0/10 and 5/10), chi-square tail probabilities, 2×2 chi-square |
| Totals | OK | 1,600 loans at months on book 0; 1,600 loans across the eight vintages; 39,085 history rows; DPD buckets sum to total exposure |
| Review data vs history | OK, identical | The 19,200 rows for 2025 equal the 2025 part of the history (test) |
| Plausibility | OK | Pooled 12-month vintage rate 4.4% is below the mean assumed PD 5.0%, as expected: no default is possible before 3 months on book. PD back-test: every assumed PD inside the 95% interval |
| Segment and mix check | Done | The two highest vintages (2023Q2 7.4%, 2024Q4 6.7%) have the highest Subprime shares (17%, 19%); stated in the README |
| Power (MDE) | Done | One vintage (n = 200) against the rest (n = 1,400), base 4.375%, α = 0.05 two-sided, power 0.8: detectable rate ≈ 9.3% (normal approximation, SciPy) |
| Change against the previous data version | Explained | January 2025 30+ rose from 1.71% to 10.19% and 90+ from 0.00% to 4.65%, because loans that defaulted in 2023–2024 stay in the book. December exposure fell from 153.29 to 106.23 million, because balances now amortize from origination instead of from January 2025. Near-prime remains the largest share of the loss proxy (47% → 46%) |
| DAX reconciliation on the new data | Not done | Needs Power BI Desktop |
| `reports/dashboard.html` regenerated | Not done in this change | Plotly could not be installed in the build environment; run `python -m src.pipeline` to regenerate it |

**Three objections a sceptical reviewer would raise**

1. *"A vintage chart on simulated data only shows what the simulation put in."* Yes: every vintage has the same credit-quality mix by design. The point is the method and the power: on a book of this size, only a doubling of the default rate is detectable, and the highest vintages coincide with the riskiest mix.
2. *"Cutting each curve at complete follow-up throws away data."* Up to two months per quarter. The alternative, Kaplan–Meier with late entry and censoring, gives the same estimate where follow-up is complete and adds a model assumption elsewhere.
3. *"No write-offs make the 90+ share unrealistic."* Agreed; it is stated under Limitations and in `docs/decisions.md` D4. Rates are comparable within this project, not with a real lender's book.
