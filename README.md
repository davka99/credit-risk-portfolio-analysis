# Credit Risk & Portfolio Analytics

A monthly risk review of a synthetic consumer-loan portfolio (1,600 loans originated 2023–2024, reviewed over 2025) that answers four questions: how much exposure is delinquent, where the expected loss sits, whether the default-probability (PD) assumptions held, and whether any origination quarter (vintage) performs worse than the others. The headline finding is that Near-prime, not Subprime, carries the largest share of the illustrative loss proxy (46% of it on 36% of exposure), while 30+ days-past-due exposure rose from 10.2% to 21.1% over the year. Python generates and analyzes the data, SQL reproduces the key queries, a Power BI project (PBIP, DAX) presents the results, and GitHub Actions runs the pytest suite.

**In plain words:** a bank lent money to 1,600 people over two years. Each month some of them pay late. This project tracks how much money is paid late, which customer groups the bank should worry about most, whether the bank's own risk estimates were right, and whether loans made in some quarters turned out worse than others. The surprise: the middle-risk group, not the riskiest one, accounts for the largest part of the expected loss, because it is much bigger.

> **All borrower data and outcomes are synthetic.** This is a portfolio case study, not a production underwriting model, a validated default-rate estimate or an IFRS 9 expected-credit-loss calculation.

[Interactive HTML dashboard](https://davka99.github.io/credit-risk-portfolio-analysis/reports/dashboard.html) · [Power BI setup](powerbi/BUILD_GUIDE.md) · [Validation](docs/VALIDATION.md)

## Business question

A portfolio team reviews the loan book every month and needs to answer three questions:

1. How much exposure is delinquent, and is it getting worse?
2. Where is the expected loss concentrated?
3. Are the PD assumptions behind the loss proxy consistent with how the portfolio actually performed?
4. Do loans originated in some quarters default more than others at the same age?

## Key findings (December 2025)

Amounts are in synthetic SEK.

| Metric | December 2025 | January 2025 |
|---|---:|---:|
| Portfolio exposure (EAD proxy) | 106.23 million | 151.78 million |
| 30+ DPD, exposure-weighted | 21.12% | 10.19% |
| 90+ DPD, exposure-weighted | 13.86% | 4.65% |
| Illustrative loss proxy | 8.66 million | 6.35 million |

- **Delinquency rose every month of 2025**, from 10.19% to 21.12% at 30+ DPD. 90+ already stood at 4.65% in January because loans that defaulted in 2023–2024 stay in the book, and it keeps building while the performing balance amortizes.
- **Near-prime carries the largest share of the loss proxy.** It holds 36% of exposure but 46% of the loss proxy and 47% of 90+ exposure. Subprime has the highest rates (46.84% at 30+ DPD) but only 14% of exposure, and 30% of the loss proxy.
- **78% of the loss proxy comes from loans already in default**; the remaining 22% is the expected loss on performing loans.
- **Early delinquency is still recoverable.** In a typical month, 21% of 30–59 DPD accounts cure and 23% roll to 60–89. From 60–89 DPD, 28% roll into default within one month.
- **The PD back-test does not show a significant miscalibration.** Observed 2025 default rates for loans current at the end of 2024, versus assumed PD: Prime 2.08% vs 1.84%, Near-prime 5.00% vs 5.69%, Subprime 13.25% vs 14.71%. With 166–769 loans per segment, every assumed PD lies inside the 95% confidence interval of the observed rate.
- **No vintage stands out.** At 12 months on book, the share of loans that reached 90+ DPD ranges from 2.1% (2023Q3) to 7.4% (2023Q2) across the eight origination quarters, against 4.4% overall. One test across all vintages finds no difference beyond sampling noise (χ²(7) = 10.8, p = 0.15). With about 200 loans per quarter, a vintage would need roughly double the average rate (about 9%) to be detected reliably.

![Share of exposure and share of the loss proxy per risk segment](assets/loss_vs_exposure_by_segment.png)

*How to read it: each pair of bars is one customer group. The light bar is its share of the money lent, the dark bar its share of the expected loss. Where the dark bar is longer, the group causes more loss than its size suggests.*

## Recommendation

1. **Plan collections capacity around Near-prime, not only Subprime.** Near-prime holds the largest share of the delinquent and defaulted exposure (43% and 47%), even though its rates are lower.
2. **Intervene before 60 DPD.** At 30–59 DPD, about one in five accounts still cures each month; at 60–89 DPD, more than a quarter default the following month.
3. **Keep the current PD assumptions, but keep testing them.** Prime defaulted slightly more than assumed and Near-prime and Subprime less, but one 12-month window cannot separate this from sampling noise. Repeat the back-test on new windows before recalibrating.
4. **Do not act on a single vintage's curve.** The highest 12-month rates (2023Q2 and 2024Q4) belong to the two quarters with the most Subprime loans (17% and 19%, against 10–15% elsewhere), so check the risk mix first, and pool quarters or use control limits before calling a vintage worse.

These recommendations follow from the synthetic data and illustrate the analysis workflow; they are not evidence about real lenders.

## What the simulation sets, and what the analysis finds

Some results follow directly from the simulation design and should not be read as discoveries:

- **Set by design:** segment PD levels (Subprime riskiest), a gradual monthly increase in delinquency onset from January 2025, the same roll and cure probabilities in every segment, and the same credit-quality mix for every origination quarter. Vintages can therefore differ only through sampling noise, random differences in mix, and the calendar months they spent in 2025.
- **Found by the analysis:** where exposure and the loss proxy concentrate given the portfolio mix, how much of the loss proxy is already defaulted, whether realized defaults are consistent with the assumed PDs, and how large a vintage difference this book can detect.

## Vintage curves

![Cumulative default rate by months on book for each origination quarter, and the 12-month rate per quarter with 95% intervals](assets/vintage_curves.png)

*How to read it: left, each line is one origination quarter; it shows the share of that quarter's loans that had reached 90+ DPD after a given number of months. Darker lines are older quarters. Right, the same share at 12 months on book, where every quarter can be compared at the same age; the grey bars are 95% intervals and the dashed line is the average of all quarters.*

| Vintage | Loans | Defaults by 12 months | Rate (95% CI) | Share of first 12 months in 2025 |
|---|---:|---:|---:|---:|
| 2023Q1 | 217 | 9 | 4.1% (2.2–7.7) | 0% |
| 2023Q2 | 175 | 13 | 7.4% (4.4–12.3) | 0% |
| 2023Q3 | 192 | 4 | 2.1% (0.8–5.2) | 0% |
| 2023Q4 | 195 | 10 | 5.1% (2.8–9.2) | 0% |
| 2024Q1 | 209 | 7 | 3.3% (1.6–6.8) | 17% |
| 2024Q2 | 224 | 8 | 3.6% (1.8–6.9) | 42% |
| 2024Q3 | 195 | 6 | 3.1% (1.4–6.5) | 67% |
| 2024Q4 | 193 | 13 | 6.7% (4.0–11.2) | 92% |

The 2024 quarters spent part of their first year in the 2025 downturn, but the simulated increase in delinquency onset (up to 66% above base by December) is too small to show at 12 months on book with about 200 loans per quarter. Each curve is shown only up to the age at which all of the quarter's loans are observed, so no point mixes loans with different follow-up. Source: `reports/vintage_curves.csv`, `reports/vintage_mob12.csv`, `reports/vintage_test.csv`.

## Dashboards

**Executive Overview** — December portfolio exposure, delinquency and loss proxy.

![Power BI Executive Overview](assets/powerbi-executive-overview.png)

*How to read it: the three cards are the December figures. The left chart shows, month by month, how large a share of the money lent is at least 30 days late (dark) and at least 90 days late (blue). The right chart shows the same 30-day share per customer group. Amounts are in millions of synthetic SEK.*

**Delinquency & Portfolio Analysis** — month, segment and product filters, trends, risk segments and exposure mix.

![Power BI Delinquency and Portfolio Analysis](assets/powerbi-delinquency-analysis.png)

*How to read it: the filters at the top change every chart on the page. The ring shows how the money lent splits by days late; the bars at the bottom show the late amounts in millions of synthetic SEK.*

## Data and model

The dataset contains 1,600 synthetic loans originated evenly from January 2023 to December 2024. `Loans` has one row per loan. `MonthlySnapshots` has one row per loan per month for the January–December 2025 review (19,200 rows) and feeds the KPIs and the Power BI report. `LoanHistory` (`data/loan_history_synthetic.csv`, 39,085 rows) has one row per loan per month from origination to December 2025 and feeds the vintage curves and the PD back-test; the 2025 rows are identical to `MonthlySnapshots`. Month-end balances are snapshots, so summing across months is not a single-month exposure.

```text
Loans (1)  ── loan_id ──>  (*) MonthlySnapshots     2025 review: month, EAD, DPD, DPD bucket
  segment, product,
  origination month,  ──>  (*) LoanHistory          origination to Dec 2025: + months on book
  assumed PD and LGD
```

Simulation rules (`src/pipeline.py`, seed `990903`):

- Every loan is current in its origination month; the first installment is due one month later. DPD can rise by at most one 30-day bucket per month.
- 90+ DPD is treated as default and is absorbing: a defaulted loan stays at 90+. There are no write-offs, so defaulted loans stay in the book.
- Current loans amortize 2.2% of the opening (origination) balance per paid installment. Missed installments are not amortized, a cured loan has paid its arrears, and defaulted balances are frozen.
- No new loans are originated in 2025, so the review follows a closed book of eight quarterly vintages.

## KPI definitions

| Measure | Definition |
|---|---|
| Exposure / EAD proxy | Simulated month-end outstanding balance; not a validated regulatory EAD. |
| 30+ / 90+ DPD rate | Balance on loans with DPD ≥ 30 / ≥ 90 divided by total balance in the same month and filter context. |
| 30+ month-on-month change | Latest selected month's 30+ rate minus the previous calendar month's rate, in percentage points. Blank when the previous month has no exposure. |
| Illustrative loss proxy | Sum of balance × PD × assumed LGD, where PD = 1 for defaulted exposures (90+ DPD) and the assumed 12-month PD otherwise. It excludes IFRS 9 staging, forward-looking scenarios and discounting. |
| Roll rate | Share of accounts moving between delinquency buckets from one month to the next; account-weighted, not exposure-weighted. |
| Observed 12-month default rate | Share of loans current (0 DPD) at the end of December 2024 that reach 90+ DPD at any month-end in January–December 2025, per segment, with a 95% Wilson confidence interval. |
| Vintage cumulative default rate | Share of a vintage's loans (origination quarter) that have reached 90+ DPD by a given number of months on book; account-weighted, with a 95% Wilson interval. Shown only for ages at which every loan in the vintage is observed. |

## Project structure

| Path | Content |
|---|---|
| `src/pipeline.py` | Data generation from origination, validation, KPIs, roll rates, PD back-test, vintage curves and test, and HTML dashboard (template in `src/templates/`) |
| `src/readme_figures.py` | The README figures (share of exposure vs share of loss proxy; vintage curves) |
| `docs/decisions.md` | Every simulation and method choice, with the reason |
| `sql/portfolio_analysis.sql` | SQLite queries: monthly delinquency, roll rates, segment loss proxy, PD back-test, vintage default rate at 12 months |
| `powerbi/` | Power BI project (PBIP with PBIR report and TMDL semantic model), DAX measures and theme |
| `tests/` | pytest suite |
| `data/`, `reports/`, `reference/` | Generated synthetic data, KPI outputs and reference values used by the tests |

## How to run

Requires Python 3.12. From the project root:

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m src.pipeline
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q -p no:cacheprovider
python -m src.pipeline
```

`src.pipeline` regenerates the data, the SQLite database, the KPI and vintage reports and the HTML dashboard (it overwrites the files in `data/` and `reports/`). To redraw the README figures, install matplotlib and run `python -m src.readme_figures`.

To open the Power BI report, open `powerbi/CreditRisk.pbip` in Power BI Desktop, set the `DataFolderPath` parameter to the absolute path of the `data` folder and refresh. See [Power BI setup](powerbi/BUILD_GUIDE.md).

## Quality assurance

- **69 Python tests pass** (2026-12-07), covering delinquency transition and balance rules over the full loan history, the loss proxy, the PD back-test and the vintage default rate in both Python and SQL, the chi-square test against known values, data contracts, reference KPI values, README figures and report structure. GitHub Actions runs the suite on every pull request and push to `main`.
- **Power BI Desktop check** (2026-11-10): on the previous version of the data (all loans originated in the second half of 2024), December exposure, 30+ and 90+ rates, month-on-month change, segment rates, delinquent-bucket amounts and the loss proxy matched the Python results. It has not been repeated on the current data.
- The full measure-by-measure reconciliation against exported DAX results and the verification log are in [Validation](docs/VALIDATION.md).

## Limitations

- All data is synthetic, and segment risk levels are set by assumption.
- Eight vintages of about 200 loans each are too few to detect vintage differences smaller than roughly a doubling of the default rate. The vintage curves are account-weighted and cover 12–33 months on book.
- There are no write-offs, prepayments or new loans in 2025, so defaulted balances accumulate in the book and inflate the 90+ share compared with a real lender.
- Roll and cure probabilities are the same in every segment, so segment differences in roll rates cannot be analyzed.
- The loss proxy is not IFRS 9 ECL and 90+ DPD is a simulation default, not a validated regulatory definition.

## Technology

Python 3.12, NumPy, pandas, Plotly, matplotlib, pytest, SQLite, Power Query (M), DAX, Power BI PBIP (PBIR and TMDL), GitHub Actions.

## License

Code: MIT (see `LICENSE`). All data in the repository is synthetic.
