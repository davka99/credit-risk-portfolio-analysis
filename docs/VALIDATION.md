# Validation and reference figures

## Python tests

Run `python -B -m pytest -q -p no:cacheprovider` from the project root after installing `requirements.txt`. The suite (60 tests, 2026-11-30) checks:

- **Simulation rules:** at most one DPD bucket per month, absorbing default at 90+, no amortization on missed installments, frozen balances in default.
- **Calculations:** the loss proxy (PD = 1 at 90+ DPD), the PD back-test and its Wilson interval, and that the SQL queries return the same results as Python.
- **Time to default:** Kaplan–Meier curves, their confidence intervals and the log-rank tests against hand calculations and against lifelines.
- **Data contracts:** unique keys, valid DPD values, non-negative balances, 12 months per loan.
- **Reference values:** monthly and segment KPIs against `reference/`, and the December figures below.
- **Report structure:** Power BI page and visual definitions.

The tests do not run DAX in a Power BI engine.

## Reference values, December 2025

| DPD bucket | Exposure | Exposure share |
|---|---:|---:|
| 0 DPD | 135,269,882.22 | 88.2447% |
| 30–59 | 6,319,797.39 | 4.1228% |
| 60–89 | 3,517,781.50 | 2.2949% |
| 90+ | 8,182,035.76 | 5.3376% |
| Total | 153,289,496.87 | 100.0000% |

Four decimal places are retained for reference; programmatic comparisons use unrounded values.

## Time to default, verification log

Figures in the README section "Time to default", from `reports/survival_km.csv` and `reports/survival_logrank.csv` (2026-11-30).

| Check | Result | Comment |
|---|---|---|
| Kaplan–Meier, known answer (6 loans, ties and censoring) | OK | Survival 5/6, 2/3, 4/9, 2/9 by hand; interval by the log-log Greenwood formula |
| Log-rank, known answer (two groups of 3, tied event times) | OK | χ²(1) = 1.283 by hand, including the (n − d)/(n − 1) tie correction |
| 1 − S(12) per segment vs observed default rate in the PD back-test | OK, diff 0.0 % | Prime 2.24 %, Near-prime 6.88 %, Subprime 11.06 % in both |
| Events in the curves vs loans that ever reach 90+ DPD | OK, 82 = 82 | 18 + 40 + 24 |
| Earliest default month | OK, month 3 | Follows from the one-bucket-per-month rule |
| Curves, intervals and test statistics vs lifelines 0.30.0 | Run in GitHub Actions | `test_matches_lifelines`; skipped locally when lifelines is not installed |
| README figures vs report files | OK | `test_reports_match_pipeline_and_readme` |
| Reconciliation against a published source | Not done | The data is synthetic; there is no external figure to reconcile against |

## Power BI Desktop check, current data

Checked on 2026-11-10 after refreshing the model on the current data. For December 2025, the report shows the same values as Python:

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

This full reconciliation passed on the previous version of the data. It has not yet been repeated on the current data; the Desktop check above covers the December figures only.
