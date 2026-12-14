# Credit Risk & Portfolio Analytics

A monthly risk review of a synthetic consumer-loan portfolio (1,600 loans, 2025) that answers three questions: how much exposure is delinquent, where the expected loss sits, and whether the default-probability (PD) assumptions held. The headline finding is that Near-prime carries about as much of the illustrative loss proxy as Subprime (45% vs 36% of it in this portfolio, on 36% vs 13% of exposure), while 30+ days-past-due exposure rose from 1.8% to 12.6% over the year. Once behind on payments, Prime loans catch up about twice as often as Subprime loans. Python generates and analyzes the data, SQL reproduces the key queries, a Power BI project (PBIP, DAX) presents the results, and GitHub Actions runs the pytest suite.

**In plain words:** a bank lends money to 1,600 people. Each month some of them pay late. This project tracks how much money is paid late, which customer groups the bank should worry about most, and whether the bank's own risk estimates were right. The surprise: the middle-risk group accounts for about as much of the expected loss as the riskiest one, because it is much bigger. And customers in the safest group who fall behind are about twice as likely to catch up as those in the riskiest group.

> **All borrower data and outcomes are synthetic.** This is a portfolio case study, not a production underwriting model, a validated default-rate estimate or an IFRS 9 expected-credit-loss calculation.

[Interactive HTML dashboard](https://davka99.github.io/credit-risk-portfolio-analysis/reports/dashboard.html) · [Power BI setup](powerbi/BUILD_GUIDE.md) · [Validation](docs/VALIDATION.md)

## Business question

A portfolio team reviews the loan book every month and needs to answer three questions:

1. How much exposure is delinquent, and is it getting worse?
2. Where is the expected loss concentrated?
3. Are the PD assumptions behind the loss proxy consistent with how the portfolio actually performed?

## Key findings (December 2025)

Amounts are in synthetic SEK.

| Metric | December 2025 | January 2025 |
|---|---:|---:|
| Portfolio exposure (EAD proxy) | 153.35 million | 201.36 million |
| 30+ DPD, exposure-weighted | 12.62% | 1.80% |
| 90+ DPD, exposure-weighted | 5.90% | 0.00% |
| Illustrative loss proxy | 7.01 million | – |

- **Delinquency rose every month** (30+ DPD from 1.80% in January to 12.62% in December). 90+ keeps building because defaulted loans stay in the book.
- **Near-prime carries about as much of the loss proxy as Subprime.** It holds 36% of exposure, 45% of the loss proxy and 48% of 90+ exposure. Subprime has the highest rates (29.68% at 30+ DPD) but only 13% of exposure, and 36% of the loss proxy. Together they carry 82% of the loss proxy on 49% of exposure. That Near-prime is *ahead* is luck of this draw, which has an unusually small Subprime segment: in 200 portfolios simulated with the same assumptions, the two segments carry a median 40% each and Near-prime is ahead in half of them ([seed sensitivity](docs/VALIDATION.md#seed-sensitivity)).
- **56% of the loss proxy comes from loans already in default**; the remaining 44% is the expected loss on performing loans.
- **Prime loans recover from early delinquency about twice as often.** From 30–59 DPD, Prime cures 32% (26–38) of the time in a month, Near-prime 17% (13–22) and Subprime 14% (9–20); the segments differ clearly (χ²(4) = 27.0, p < 0.001). Across the portfolio, 22% of 30–59 DPD accounts cure and 25% roll to 60–89 in a month, and 32% of 60–89 DPD accounts roll into default.
- **From 60–89 DPD the segments also differ, but the evidence is thin** (χ²(4) = 10.1, p = 0.039; still below 0.05 after Holm adjustment for the two tests). Prime rolls into default 25% (16–36) of the time, Subprime 36% (27–47). With 65–117 month pairs per segment, the test has 65% power to detect the difference built into the simulation, so a new year of data would miss it about one time in three.
- **The PD back-test does not show a significant miscalibration.** Observed 12-month default rates versus assumed PD: Prime 1.99% vs 1.84%, Near-prime 6.88% vs 5.74%, Subprime 13.36% vs 14.67%. With 217–802 loans per segment, every assumed PD lies inside the 95% confidence interval of the observed rate.

![Share of exposure and share of the loss proxy per risk segment](assets/loss_vs_exposure_by_segment.png)

*How to read it: each pair of bars is one customer group. The light bar is its share of the money lent, the dark bar its share of the expected loss. Where the dark bar is longer, the group causes more loss than its size suggests.*

![Monthly cure and roll rates per risk segment with 95% intervals](assets/roll_rates_by_segment.png)

*How to read it: each dot is the share of late accounts in a group that caught up (top) or fell one step further behind (bottom) by the next month. The line is the 95% interval and the hollow diamond the probability the simulation was set to. Where the lines overlap a lot, the data cannot tell the groups apart.*

## Recommendation

1. **Plan collections capacity around Near-prime, not only Subprime.** Near-prime holds the most delinquent exposure (44% of 30+ exposure vs 31% for Subprime), even though its rates are lower, because it is almost three times as large. This holds in 90% of the simulated portfolios.
2. **Intervene before 60 DPD, first in Near-prime and Subprime.** At 30–59 DPD, about a third of Prime accounts cure each month, but only 14–17% of Near-prime and Subprime accounts; at 60–89 DPD, about a third of accounts default the following month.
3. **Do not set segment-specific roll assumptions at 60–89 DPD from one year of data.** The difference is there, but the intervals are wide; pool more months before using segment rates in a loss forecast.
4. **Keep the current PD assumptions, but keep testing them.** Prime and Near-prime defaulted more than assumed and Subprime less, but one 12-month window cannot separate this from sampling noise. Repeat the back-test on new windows and vintages before recalibrating.

These recommendations follow from the synthetic data and illustrate the analysis workflow; they are not evidence about real lenders.

## What the simulation sets, and what the analysis finds

Some results follow directly from the simulation design and should not be read as discoveries:

- **Set by design:** segment PD levels (Subprime riskiest), a gradual monthly increase in delinquency onset, and roll and cure probabilities per segment: Prime cures most and rolls least, Subprime the opposite ([decision D10](docs/decisions.md#d10--segment-specific-roll-and-cure-probabilities)). That the segments differ in cure and roll rates is therefore built in, not a discovery.
- **Found by the analysis:** where exposure and the loss proxy concentrate given the portfolio mix, how much of the loss proxy is already defaulted, whether realized defaults are consistent with the assumed PDs, and how much of the built-in cure and roll differences one year of data can detect.

## Dashboards

**Executive Overview** — December portfolio exposure, delinquency and loss proxy.

![Power BI Executive Overview](assets/powerbi-executive-overview.png)

*How to read it: the three cards are the December figures. The left chart shows, month by month, how large a share of the money lent is at least 30 days late (dark) and at least 90 days late (blue). The right chart shows the same 30-day share per customer group. Amounts are in millions of synthetic SEK.*

**Delinquency & Portfolio Analysis** — month, segment and product filters, trends, risk segments and exposure mix.

![Power BI Delinquency and Portfolio Analysis](assets/powerbi-delinquency-analysis.png)

*How to read it: the filters at the top change every chart on the page. The ring shows how the money lent splits by days late; the bars at the bottom show the late amounts in millions of synthetic SEK.*

## Data and model

The dataset contains 1,600 synthetic loans and 19,200 monthly observations for January–December 2025. `Loans` has one row per loan; `MonthlySnapshots` has one row per loan per month, linked one-to-many on `loan_id`. Month-end balances are snapshots, so summing across months is not a single-month exposure.

```text
Loans (1)  ── loan_id ──>  (*) MonthlySnapshots
  segment, product,              month, EAD, DPD,
  assumed PD and LGD             DPD bucket
```

Simulation rules (`src/pipeline.py`, seed `990903`):

- Every loan is current at the start of the window. DPD can rise by at most one 30-day bucket per month.
- 90+ DPD is treated as default and is absorbing: a defaulted loan stays at 90+.
- Roll and cure probabilities depend on the segment. Per month, Prime / Near-prime / Subprime: cure from 30–89 DPD 28% / 19% / 12%, roll 30–59 → 60–89 18% / 25% / 33%, roll 60–89 → 90+ 22% / 30% / 40%. Delinquency onset is scaled per segment (×2.14 / ×1 / ×0.57) so that each segment's simulated 12-month default rate stays where it was before, and the assumed PDs remain the right benchmark for the back-test.
- Current loans amortize 2.2% of the opening balance per paid installment. Missed installments are not amortized, a cured loan has paid its arrears, and defaulted balances are frozen.

## KPI definitions

| Measure | Definition |
|---|---|
| Exposure / EAD proxy | Simulated month-end outstanding balance; not a validated regulatory EAD. |
| 30+ / 90+ DPD rate | Balance on loans with DPD ≥ 30 / ≥ 90 divided by total balance in the same month and filter context. |
| 30+ month-on-month change | Latest selected month's 30+ rate minus the previous calendar month's rate, in percentage points. Blank when the previous month has no exposure. |
| Illustrative loss proxy | Sum of balance × PD × assumed LGD, where PD = 1 for defaulted exposures (90+ DPD) and the assumed 12-month PD otherwise. It excludes IFRS 9 staging, forward-looking scenarios and discounting. |
| Roll rate | Share of accounts moving between delinquency buckets from one month to the next; account-weighted, not exposure-weighted. |
| Segment cure / roll rate | For loan-months at 30–59 or 60–89 DPD in a segment: share that is current (cure) or one bucket worse (roll) at the next month-end, pooled over January–December 2025, with a 95% Wilson interval. |
| Observed 12-month default rate | Share of loans in a segment that reach 90+ DPD at any point in the 12-month window, with a 95% Wilson confidence interval. |

## Project structure

| Path | Content |
|---|---|
| `src/pipeline.py` | Data generation, validation, KPIs, roll rates, PD back-test and HTML dashboard (template in `src/templates/`) |
| `src/segment_rolls.py` | Cure and roll rates per segment, chi-square test across segments and its power |
| `src/seed_sensitivity.py` | Re-runs the simulation with 200 other seeds to show which headline results depend on the draw |
| `src/readme_figures.py` | The README figures (share of exposure vs share of loss proxy; cure and roll rates per segment) |
| `docs/decisions.md` | Every simulation and method choice, with the reason |
| `sql/portfolio_analysis.sql` | SQLite queries: monthly delinquency, roll rates, segment loss proxy, PD back-test, segment cure and roll rates |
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

`src.pipeline` regenerates the data, the SQLite database, the KPI reports and the HTML dashboard (it overwrites the files in `data/` and `reports/`). To redraw the README figures, install matplotlib and run `python -m src.readme_figures`. `python -m src.seed_sensitivity` repeats the headline results for 200 other seeds (about 15 seconds).

To open the Power BI report, open `powerbi/CreditRisk.pbip` in Power BI Desktop, set the `DataFolderPath` parameter to the absolute path of the `data` folder and refresh. See [Power BI setup](powerbi/BUILD_GUIDE.md).

## Quality assurance

- **66 Python tests pass** (2026-12-14; GitHub Actions runs 65, because the chi-square cross-check against SciPy is skipped when SciPy is not installed), covering delinquency transition rules, balance rules, the loss proxy, the PD back-test and the segment cure and roll rates in both Python and SQL, data contracts, reference KPI values and report structure. GitHub Actions runs the suite on every pull request and push to `main`.
- **Power BI Desktop check** (2026-11-10): December exposure, rates, delinquent-bucket amounts and the loss proxy matched the Python results on the previous version of the data, before roll and cure rates became segment-specific. It has not been repeated on the current data, and the dashboard screenshots above show the previous data.
- The full measure-by-measure reconciliation against exported DAX results is described in [Validation](docs/VALIDATION.md); it has not been repeated on the current data.

## Limitations

- All data is synthetic, and segment risk levels are set by assumption.
- The observation window is 12 months for loans originated within six months of each other, so vintage analysis is not meaningful on this data.
- Roll and cure probabilities differ by segment by assumption and are constant over time and across loans within a segment. Real roll rates also move with the economy and the borrower. The intervals assume that next month's bucket depends only on this month's bucket (a Markov chain); real data would need intervals clustered by loan.
- All results come from one simulated portfolio. Results that depend on the draw are marked; see the [seed sensitivity](docs/VALIDATION.md#seed-sensitivity).
- The loss proxy is not IFRS 9 ECL and 90+ DPD is a simulation default, not a validated regulatory definition.

## Technology

Python 3.12, NumPy, pandas, Plotly, matplotlib, pytest, SQLite, Power Query (M), DAX, Power BI PBIP (PBIR and TMDL), GitHub Actions.

## License

Code: MIT (see `LICENSE`). All data in the repository is synthetic.
