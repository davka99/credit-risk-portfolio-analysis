# Validation and reference figures

## Python tests

Run `python -B -m pytest -q -p no:cacheprovider` from the project root after installing `requirements.txt`. The suite (66 tests, 2026-12-14; one SciPy cross-check is skipped when SciPy is not installed, as in GitHub Actions) checks:

- **Simulation rules:** at most one DPD bucket per month, absorbing default at 90+, no amortization on missed installments, frozen balances in default.
- **Calculations:** the loss proxy (PD = 1 at 90+ DPD), the PD back-test and its Wilson interval, the segment cure and roll rates with their chi-square test, and that the SQL queries return the same results as Python.
- **Segment transition rules:** probabilities are valid and ordered by segment, Near-prime paths are unchanged by the segment table, a large simulated sample recovers the set probabilities, and the onset scale keeps each segment's default rate.
- **Data contracts:** unique keys, valid DPD values, non-negative balances, 12 months per loan.
- **Reference values:** monthly and segment KPIs against `reference/`, and the December figures below.
- **Report structure:** Power BI page and visual definitions.

The tests do not run DAX in a Power BI engine.

## Reference values, December 2025

| DPD bucket | Exposure | Exposure share |
|---|---:|---:|
| 0 DPD | 134,001,988.46 | 87.3816% |
| 30–59 | 6,967,437.84 | 4.5434% |
| 60–89 | 3,332,904.28 | 2.1734% |
| 90+ | 9,050,287.65 | 5.9016% |
| Total | 153,352,618.23 | 100.0000% |

Four decimal places are retained for reference; programmatic comparisons use unrounded values.

## Power BI Desktop check, previous data

Checked on 2026-11-10 on the previous version of the data, before roll and cure rates became segment-specific (decision D10). It has not been repeated on the current data; the values below are the previous ones and no longer match the Python results. For December 2025, the report showed the same values as Python:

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

## Segment cure and roll rates (decision D10), verification log 2026-12-14

| Check | Result | Comment |
|---|---|---|
| Rates per segment, pandas vs SQL (query 5) | OK, 6/6 bucket–segment rows identical to 6 decimals | `test_rates_sum_to_one_and_match_sql` |
| Chi-square statistic and p-value, own closed form vs `scipy.stats.chi2_contingency` | OK, both buckets equal (30–59: χ² = 26.99, p = 2.0e-5; 60–89: χ² = 10.09, p = 0.039) | `test_homogeneity_test_matches_scipy` |
| Known-answer case: four hand-built loans with cure, stay, roll, default and a censored last month | OK | `test_known_answer_counts_and_rates` |
| Known values: Wilson 0/10 and 5/10, χ² tail at the 5 % critical values for 2 and 4 df | OK | |
| Rates sum to 100 % per bucket and segment | OK | |
| Parameter recovery, 1,600 loans: set probability inside the 95 % interval | 18 of 18 | Expected about 17 of 18 by chance |
| Parameter recovery, 20,000 loans: every rate within 3.29 standard errors of the set probability | OK | `test_large_sample_recovers_set_probabilities` |
| Near-prime paths unchanged by the segment table | OK, identical | `test_near_prime_paths_unchanged_by_segment_rates` |
| Segment 12-month default rates kept by the onset scale (60,000 loans, vs old common rates) | OK, within 10 % | `test_onset_scale_keeps_segment_default_rates` |
| Power of the test at the set probabilities | 30–59: 98 %, 60–89: 65 % | 5,000 simulated samples of the observed size; twice the data gives about 94 % at 60–89 |
| Size of the test when all segments are equal | about 5 % | `test_power_extremes` |
| Plausibility: order Prime > Near-prime > Subprime for cure, opposite for roll | OK at 30–59; at 60–89 the intervals overlap | |
| Portfolio roll matrix: rows sum to 100 % | OK | existing test |
| PD back-test after the change: every assumed PD inside the 95 % interval | OK, 3/3 | Prime 1.99 % vs 1.84 %, Near-prime 6.88 % vs 5.74 %, Subprime 13.36 % vs 14.67 % |
| README numbers against `reports/segment_roll_*.csv` | OK | `test_readme_numbers_match_reports` |
| Pipeline run twice from scratch | OK, identical CSV outputs | fixed seed |
| DAX reconciliation and Power BI screenshots on the new data | Not done | Needs Power BI Desktop |

**Three objections a sceptical reviewer would raise**

1. *"The segment differences are built into the simulation, so finding them proves nothing."* Agreed, and the README says so. What the analysis adds is how well one year of data recovers them: clearly at 30–59 DPD, only weakly at 60–89 DPD (65 % power).
2. *"Month pairs from the same loan are not independent."* In this simulation they are, given the bucket, because the rules are a first-order Markov chain (D10). With real data the intervals would need clustering by loan, and would be wider.
3. *"Changing onset after seeing results is tuning."* The onset scale was added because the first run broke the link between the assumed PD and the simulated default rate, which the back-test relies on. The scale targets the default rates of the previous design, not any result in the README, and the change is logged in D10.

## Seed sensitivity

`python -m src.seed_sensitivity` re-simulates the portfolio with seeds 1–200 (same assumptions, other random draws) and writes `reports/seed_sensitivity.csv`. Result on 2026-12-14:

| Result | Published seed | Median of 200 seeds | 2.5–97.5 percentile |
|---|---:|---:|---:|
| 30+ DPD rate, December | 12.62 % | 14.13 % | 12.34–15.91 % |
| Subprime share of exposure | 13.2 % | 15.3 % | 13.3–17.4 % |
| Near-prime share of loss proxy | 45.4 % | 40.3 % | 33.2–47.8 % |
| Subprime share of loss proxy | 36.4 % | 40.3 % | 32.6–48.2 % |
| Prime share of loss proxy | 18.2 % | 19.2 % | 14.8–25.4 % |
| Defaulted share of loss proxy | 56.2 % | 56.4 % | 49.0–62.0 % |
| Near-prime share of 30+ exposure | 44.1 % | 39.9 % | 32.7–47.7 % |
| Subprime share of 30+ exposure | 30.9 % | 31.3 % | 23.8–38.6 % |

- Near-prime carries more of the loss proxy than Subprime in 49.5 % of the seeds (47.5 % under the old common roll and cure rates). The earlier README statement that Near-prime, not Subprime, carries the largest share was therefore luck of the draw; the README now says the two carry about the same.
- Near-prime holds more 30+ exposure than Subprime in 90 % of the seeds.
- The segment test rejects at 5 % in 98.5 % of the seeds at 30–59 DPD and 73 % at 60–89 DPD, in line with the simulated power.
- The published seed has an unusually small Subprime segment (217 loans; a smaller exposure share than in 98.5 % of the seeds), which is why its 30+ rate is at the low end. The seed is kept, because changing it to get more typical numbers would be choosing results.
