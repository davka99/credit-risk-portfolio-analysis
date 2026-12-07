"""Fully synthetic loan-portfolio case study. Reproducible and non-regulatory.

Run ``python -m src.pipeline`` from the project root to regenerate the synthetic data,
the SQLite database, the KPI reports and the HTML dashboard.
"""
from pathlib import Path
from string import Template
import math
import sqlite3

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
REPORTS = ROOT / 'reports'
TEMPLATES = Path(__file__).resolve().parent / 'templates'
SEED = 990903

SEGMENTS = ['Prime', 'Near-prime', 'Subprime']
BUCKETS = ['Current', '30-59', '60-89', '90+']

# Simulation assumptions (see docs/decisions.md). All values are illustrative.
SEGMENT_MIX = [.49, .36, .15]                 # share of loans per segment
SEGMENT_PD = {'Prime': .018, 'Near-prime': .055, 'Subprime': .145}  # base 12-month PD
PRODUCTS = ['Personal loan', 'Auto loan']
PRODUCT_MIX = [.72, .28]
ADVERSE_DRIFT = .06    # from January 2025, delinquency onset rises by 6 % of its base level per month
ROLL_30_TO_60 = .25    # monthly probability of rolling from 30-59 to 60-89 DPD
ROLL_60_TO_90 = .30    # monthly probability of rolling from 60-89 to 90+ DPD (default)
CURE = .19             # monthly probability that a 30-89 DPD loan pays all arrears
AMORTIZATION = .022    # share of the opening balance repaid per paid installment

# Calendar. Loans are originated evenly over 2023-2024 (eight quarterly vintages) and
# followed from origination to December 2025. The portfolio review covers 2025.
HISTORY_START = pd.Period('2023-01', freq='M')
ORIGINATION_MONTHS = 24      # originations from January 2023 to December 2024
REVIEW_START = pd.Period('2025-01', freq='M')
REVIEW_MONTHS = 12           # January-December 2025


def generate_history(n=1600):
    """Simulate ``n`` loans month by month from origination to December 2025.

    Returns ``(accounts, history)``: one row per loan, and one row per loan and month-end
    from the origination month (``months_on_book`` 0) to December 2025.
    """
    rng = np.random.default_rng(SEED)
    origination = rng.integers(0, ORIGINATION_MONTHS, n)  # months after January 2023
    loan_id = np.arange(100001, 100001 + n)
    segment = rng.choice(SEGMENTS, n, p=SEGMENT_MIX)
    product = rng.choice(PRODUCTS, n, p=PRODUCT_MIX)
    balance0 = rng.uniform(22000, 240000, n).round(2)
    pd_12m = np.select([segment == s for s in SEGMENTS], [SEGMENT_PD[s] for s in SEGMENTS])
    pd_12m = np.clip(pd_12m * rng.lognormal(0, .25, n), .002, .6)
    lgd = rng.uniform(.25, .65, n)
    accounts = pd.DataFrame({
        'loan_id': loan_id,
        'segment': segment,
        'product': product,
        'origination_date': (HISTORY_START + origination).astype(str),
        'opening_balance': balance0,
        'pd_12m_assumed': pd_12m.round(6),
        'lgd_assumed': lgd.round(6),
    })

    review_offset = (REVIEW_START - HISTORY_START).n
    dpd = np.zeros(n, dtype=int)
    paid = np.zeros(n, dtype=int)  # installments paid since origination
    records = []
    for t in range(review_offset + REVIEW_MONTHS):
        mob = t - origination              # months on book; negative = not yet originated
        on_book = mob >= 0
        # 30+ delinquency probabilities respond to credit quality and, from January 2025,
        # a mild adverse environment that affects every loan in the same calendar month.
        adverse = 1 + ADVERSE_DRIFT * max(0, t - review_offset)
        p_onset = np.minimum(pd_12m / 3 * adverse, .4)
        # Each loan makes at most one transition per month. Every rule reads the
        # start-of-month state (prev), so a loan cannot pass several buckets at once.
        # The first installment is due one month after origination (months_on_book 1).
        prev = dpd.copy()
        u = rng.random(n)
        due = mob >= 1
        dpd = np.where(due & (prev == 0) & (u < p_onset), 30, prev)         # new delinquency
        dpd = np.where(due & (prev == 30) & (u < ROLL_30_TO_60), 60, dpd)   # roll 30 -> 60
        dpd = np.where(due & (prev == 60) & (u < ROLL_60_TO_90), 90, dpd)   # roll 60 -> 90
        # Cure uses the top of the same draw, so it can never coincide with a roll.
        # 90+ is default and absorbing: no rule moves a loan out of prev == 90.
        dpd = np.where(due & (prev > 0) & (prev < 90) & (u > 1 - CURE), 0, dpd)
        # Linear amortization of 2.2% of the opening balance per paid installment.
        # Installments due by month-end: months_on_book. Each 30 DPD is one missed
        # installment, and a cured loan has paid all arrears. Defaulted loans (90+) stop
        # paying, so their balance is frozen at the level reached before default.
        paid = np.where(dpd >= 90, paid, np.maximum(0, mob - dpd // 30))
        ead = np.maximum(0, balance0 * (1 - AMORTIZATION * paid)).round(2)
        buckets = np.select(
            [dpd == 0, dpd == 30, dpd == 60, dpd >= 90], BUCKETS, default='Current'
        )
        month = str(HISTORY_START + t)
        idx = np.flatnonzero(on_book)
        records.extend(zip(loan_id[idx], [month] * len(idx), mob[idx], ead[idx], dpd[idx],
                           buckets[idx]))

    history = pd.DataFrame(
        records, columns=['loan_id', 'month', 'months_on_book', 'ead', 'dpd', 'dpd_bucket']
    )
    return accounts, history


def review_window(history, start=REVIEW_START, months=REVIEW_MONTHS):
    """Month-end snapshots in the review window, in the column layout of the snapshot table."""
    window = [str(start + m) for m in range(months)]
    snapshots = history[history.month.isin(window)]
    return snapshots[['loan_id', 'month', 'ead', 'dpd', 'dpd_bucket']].reset_index(drop=True)


def generate(n=1600, months=REVIEW_MONTHS):
    """Simulate ``n`` loans and return ``(accounts, snapshots)`` for the 2025 review window.

    ``snapshots`` has one row per loan and month-end from January 2025. Every loan was
    originated before 2025, so each loan has ``months`` rows.
    """
    accounts, history = generate_history(n)
    return accounts, review_window(history, months=months)


def validate(accounts, snapshots, history=None):
    """Data contracts: unique keys, valid DPD values, a full 12-month review panel and,
    if given, a gap-free history from origination that contains the review panel."""
    assert accounts.loan_id.is_unique
    assert not snapshots.duplicated(['loan_id', 'month']).any()
    assert snapshots.ead.ge(0).all()
    assert snapshots.dpd.isin([0, 30, 60, 90]).all()
    assert snapshots.loan_id.isin(accounts.loan_id).all()
    assert snapshots.groupby('loan_id').month.nunique().eq(12).all()
    if history is not None:
        assert not history.duplicated(['loan_id', 'month']).any()
        assert set(history.loan_id) == set(accounts.loan_id)
        first = history.sort_values('month').groupby('loan_id').first()
        origination = accounts.set_index('loan_id').origination_date
        assert first.month.eq(origination.reindex(first.index)).all()
        assert first.months_on_book.eq(0).all() and first.dpd.eq(0).all()
        span = history.groupby('loan_id').months_on_book.agg(['min', 'max', 'count'])
        assert span['count'].eq(span['max'] - span['min'] + 1).all()  # no gaps
        merged = snapshots.merge(history, on=['loan_id', 'month'], suffixes=('', '_h'),
                                 validate='one_to_one')
        assert len(merged) == len(snapshots)
        assert merged.dpd.eq(merged.dpd_h).all() and merged.ead.eq(merged.ead_h).all()


def analyze(accounts, snapshots):
    """Monthly KPIs, latest-month segment KPIs and one-month roll rates.

    Returns ``(monthly, segments, roll, latest)``.
    """
    joined = snapshots.merge(accounts, on='loan_id', validate='many_to_one')
    # Defaulted exposures (90+ DPD) carry PD = 1; performing loans use the assumed 12-month PD.
    joined['pd_effective'] = np.where(joined.dpd >= 90, 1.0, joined.pd_12m_assumed)
    joined['ecl_12m_illustrative'] = joined.ead * joined.pd_effective * joined.lgd_assumed
    joined['delinq_ead'] = np.where(joined.dpd >= 30, joined.ead, 0)
    joined['severe_ead'] = np.where(joined.dpd >= 90, joined.ead, 0)

    monthly = joined.groupby('month', as_index=False).agg(
        exposure=('ead', 'sum'),
        delinquent_ead=('delinq_ead', 'sum'),
        severe_ead=('severe_ead', 'sum'),
        illustrative_ecl=('ecl_12m_illustrative', 'sum'),
        loans=('loan_id', 'nunique'),
    )
    monthly['dq30_pct'] = monthly.delinquent_ead / monthly.exposure * 100
    monthly['dq90_pct'] = monthly.severe_ead / monthly.exposure * 100

    latest = joined[joined.month == joined.month.max()].copy()
    segments = latest.groupby('segment', as_index=False).agg(
        exposure=('ead', 'sum'),
        delinquent_ead=('delinq_ead', 'sum'),
        ecl=('ecl_12m_illustrative', 'sum'),
        accounts=('loan_id', 'nunique'),
    )
    segments['dq30_pct'] = segments.delinquent_ead / segments.exposure * 100
    segments['segment'] = pd.Categorical(segments['segment'], SEGMENTS, ordered=True)
    segments = segments.sort_values('segment')

    trans = joined.sort_values(['loan_id', 'month']).copy()
    trans['next_bucket'] = trans.groupby('loan_id').dpd_bucket.shift(-1)
    transitions = (
        trans.dropna(subset=['next_bucket'])
        .groupby(['dpd_bucket', 'next_bucket'], observed=True)
        .size()
        .unstack(fill_value=0)
    )
    transitions = transitions.reindex(index=BUCKETS, columns=BUCKETS, fill_value=0)
    roll = transitions.div(transitions.sum(axis=1), axis=0) * 100
    return monthly, segments, roll, latest


def wilson_interval(successes, trials, z=1.959964):
    """95% Wilson score interval for a binomial proportion; returns ``(low, high)``."""
    n = np.asarray(trials, dtype=float)
    p = np.asarray(successes, dtype=float) / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return np.clip(centre - half, 0, 1), np.clip(centre + half, 0, 1)


def pd_backtest(accounts, history, start=str(REVIEW_START - 1), months=REVIEW_MONTHS):
    """Compare the assumed 12-month PD with the observed 12-month default rate per segment.

    Population: loans that are current (0 DPD) at the ``start`` month-end (December 2024).
    A loan counts as defaulted if it reaches 90+ DPD in any of the following ``months``
    month-ends (January-December 2025). Every loan in the population is observed for the
    full window, so the observed rate is directly comparable with a 12-month PD.
    """
    start = pd.Period(start, freq='M')
    window = [str(start + m) for m in range(1, months + 1)]
    current = history.loc[(history.month == str(start)) & (history.dpd == 0), 'loan_id']
    defaulted = (
        history[history.loan_id.isin(current) & history.month.isin(window)]
        .groupby('loan_id').dpd.max().ge(90)
        .reindex(current, fill_value=False).rename('defaulted')
    )
    joined = accounts.merge(defaulted, left_on='loan_id', right_index=True, validate='one_to_one')
    result = joined.groupby('segment', as_index=False).agg(
        loans=('loan_id', 'count'),
        defaults=('defaulted', 'sum'),
        assumed_pd=('pd_12m_assumed', 'mean'),
        observed_default_rate=('defaulted', 'mean'),
    )
    result['observed_to_assumed'] = result.observed_default_rate / result.assumed_pd
    # 95% Wilson score interval for the observed default rate (binomial sampling noise).
    result['ci95_low'], result['ci95_high'] = wilson_interval(result.defaults, result.loans)
    result['assumed_within_ci'] = result.assumed_pd.between(result.ci95_low, result.ci95_high)
    result['segment'] = pd.Categorical(result['segment'], SEGMENTS, ordered=True)
    return result.sort_values('segment').reset_index(drop=True)


def vintage_curves(accounts, history):
    """Cumulative default rate by months on book for each quarterly origination vintage.

    A vintage is the calendar quarter of origination. ``cum_default_rate`` at months on
    book k is the share of the vintage's loans that have reached 90+ DPD by month k.
    A vintage is shown only up to the last month on book at which every one of its loans
    is observed, so no point mixes loans with different follow-up (no censoring).
    """
    vintage = pd.PeriodIndex(accounts.origination_date, freq='M').asfreq('Q').astype(str)
    loans = pd.DataFrame({'loan_id': accounts.loan_id.to_numpy(), 'vintage': vintage})
    h = history[['loan_id', 'month', 'months_on_book', 'dpd']].merge(
        loans, on='loan_id', validate='many_to_one'
    )
    h = h.sort_values(['loan_id', 'months_on_book'])
    h['defaulted'] = h.dpd.ge(90).astype(int).groupby(h.loan_id).cummax()
    # Last months on book observed for every loan in the vintage.
    max_mob = h.groupby('loan_id').months_on_book.max().rename('max_mob')
    complete = loans.join(max_mob, on='loan_id').groupby('vintage').max_mob.min()
    h = h[h.months_on_book <= h.vintage.map(complete)]
    curves = h.groupby(['vintage', 'months_on_book'], as_index=False).agg(
        loans=('loan_id', 'nunique'), defaults=('defaulted', 'sum'),
    )
    curves['cum_default_rate'] = curves.defaults / curves.loans
    curves['ci95_low'], curves['ci95_high'] = wilson_interval(curves.defaults, curves.loans)
    return curves.sort_values(['vintage', 'months_on_book']).reset_index(drop=True)


def vintage_comparison(curves, accounts=None, months_on_book=12):
    """Cumulative default rate per vintage at a fixed age, and the share of each
    vintage's first ``months_on_book`` months that fell in the 2025 review window.

    With ``accounts``, the vintage's risk mix is added (mean assumed PD and Subprime
    share), so a difference between vintages can be checked against a change in mix.
    """
    at = curves[curves.months_on_book == months_on_book].copy()
    first_month = pd.PeriodIndex(at.vintage, freq='Q').asfreq('M', 'start')
    # Months on book 1..k for a loan originated in month o fall in calendar months o+1..o+k.
    # Average over the three origination months of the quarter.
    share = []
    for start in first_month:
        months = [start + o + j for o in range(3) for j in range(1, months_on_book + 1)]
        share.append(np.mean([m >= REVIEW_START for m in months]))
    at['share_of_months_in_2025'] = share
    if accounts is not None:
        vintage = pd.PeriodIndex(accounts.origination_date, freq='M').asfreq('Q').astype(str)
        mix = accounts.assign(vintage=vintage).groupby('vintage').agg(
            assumed_pd_mean=('pd_12m_assumed', 'mean'),
            subprime_share=('segment', lambda x: (x == 'Subprime').mean()),
        )
        at = at.join(mix, on='vintage')
    return at.reset_index(drop=True)


def chi2_sf(x, df):
    """Upper-tail probability of the chi-square distribution (closed form, integer df)."""
    x = float(x)
    if x <= 0:
        return 1.0
    if df % 2 == 0:
        term, total = 1.0, 1.0
        for j in range(1, df // 2):
            term *= (x / 2) / j
            total += term
        return math.exp(-x / 2) * total
    term, total = math.sqrt(2 * x / math.pi), 0.0
    for j in range(1, (df + 1) // 2):
        if j > 1:
            term *= x / (2 * j - 1)
        total += term
    return math.erfc(math.sqrt(x / 2)) + math.exp(-x / 2) * total


def homogeneity_test(defaults, loans):
    """Pearson chi-square test that all groups share one default rate.

    Returns ``(statistic, df, p_value)``; one test across all groups instead of many
    pairwise comparisons.
    """
    defaults = np.asarray(defaults, dtype=float)
    loans = np.asarray(loans, dtype=float)
    observed = np.column_stack([defaults, loans - defaults])
    expected = np.outer(loans, observed.sum(axis=0)) / loans.sum()
    statistic = float(((observed - expected) ** 2 / expected).sum())
    df = len(loans) - 1
    return statistic, df, chi2_sf(statistic, df)


def make_dashboard(monthly, segments, roll, latest):
    """Write the self-contained interactive dashboard to reports/dashboard.html."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    navy = '#182B42'
    blue = '#316B9B'
    orange = '#D38B52'
    ink = '#182B42'
    segment_colors = [navy, blue, orange]
    last = monthly.iloc[-1]
    headline = (
        f"{last.exposure/1e6:,.1f}M",
        f"{last.dq30_pct:.1f}%",
        f"{last.illustrative_ecl/1e6:,.2f}M",
    )

    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=[
            'Delinquency trend (exposure weighted)',
            'Exposure by risk segment',
            'Roll rates between monthly buckets',
            'Illustrative ECL by segment',
        ],
        specs=[[{'type': 'xy'}, {'type': 'xy'}], [{'type': 'heatmap'}, {'type': 'xy'}]],
        horizontal_spacing=.15,
        vertical_spacing=.22,
    )
    percent_hover = '%{x}<br>%{y:.2f}%<extra></extra>'
    fig.add_trace(
        go.Scatter(x=monthly.month, y=monthly.dq30_pct, name='30+ DPD',
                   line={'color': blue, 'width': 3}, mode='lines+markers',
                   hovertemplate=percent_hover),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(x=monthly.month, y=monthly.dq90_pct, name='90+ DPD',
                   line={'color': orange, 'width': 2}, mode='lines',
                   hovertemplate=percent_hover),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=segments.segment.astype(str), y=segments.exposure / 1e6,
               marker_color=segment_colors, showlegend=False,
               hovertemplate='%{x}<br>%{y:.1f}M<extra></extra>'),
        row=1, col=2,
    )
    fig.add_trace(
        go.Heatmap(x=roll.columns.tolist(), y=roll.index.tolist(), z=roll.to_numpy(),
                   colorscale=[[0, '#F1F5F9'], [.5, '#98B6D0'], [1, navy]], zmin=0, zmax=100,
                   text=np.round(roll.to_numpy(), 1), texttemplate='%{text:.1f}%',
                   hovertemplate='%{y} → %{x}: %{z:.1f}%<extra></extra>', showscale=False),
        row=2, col=1,
    )
    fig.add_trace(
        go.Bar(x=segments.segment.astype(str), y=segments.ecl / 1e6,
               marker_color=segment_colors, showlegend=False,
               hovertemplate='%{x}<br>%{y:.2f}M<extra></extra>'),
        row=2, col=2,
    )
    fig.update_layout(
        height=760,
        margin={'l': 55, 'r': 35, 't': 75, 'b': 45},
        plot_bgcolor='white',
        paper_bgcolor='white',
        font={'family': 'Arial', 'color': ink, 'size': 12},
        legend={'orientation': 'h', 'y': 1.12, 'x': 0},
        title={'text': 'PORTFOLIO RISK | Analyst view', 'x': .045,
               'font': {'size': 18, 'color': navy}},
    )
    fig.update_xaxes(showgrid=False, linecolor='#E5EAF0')
    fig.update_yaxes(gridcolor='#E5EAF0', zeroline=False)
    fig.update_yaxes(title_text='Delinquent EAD (%)', row=1, col=1)
    fig.update_yaxes(title_text='Exposure (M SEK, synthetic)', row=1, col=2)
    fig.update_yaxes(title_text='ECL proxy (M SEK)', row=2, col=2)

    content = fig.to_html(full_html=False, include_plotlyjs=True,
                          config={'displaylogo': False, 'responsive': True})
    labels = ['Exposure', '30+ DPD · EAD weighted', 'ECL proxy · not IFRS 9']
    metrics = ''.join(
        f'<div class="metric"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div></div>'
        for label, value in zip(labels, headline)
    )
    template = Template((TEMPLATES / 'dashboard.html').read_text(encoding='utf8'))
    html = template.substitute(metrics=metrics, content=content)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / 'dashboard.html').write_text(html, encoding='utf8')
    if _has_kaleido():
        fig.write_image(REPORTS / 'dashboard_charts.png', width=1280, height=760, scale=1)


def _has_kaleido():
    try:
        import kaleido  # noqa: F401
    except ImportError:
        return False
    return True


def main(dashboard=True):
    DATA.mkdir(exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    accounts, history = generate_history()
    snapshots = review_window(history)
    validate(accounts, snapshots, history)
    accounts.to_csv(DATA / 'loans_synthetic.csv', index=False)
    snapshots.to_csv(DATA / 'monthly_snapshots_synthetic.csv', index=False)
    history.to_csv(DATA / 'loan_history_synthetic.csv', index=False)
    with sqlite3.connect(DATA / 'portfolio.sqlite') as con:
        accounts.to_sql('loans', con, if_exists='replace', index=False)
        snapshots.to_sql('snapshots', con, if_exists='replace', index=False)
        history.to_sql('history', con, if_exists='replace', index=False)

    monthly, segments, roll, latest = analyze(accounts, snapshots)
    monthly.to_csv(REPORTS / 'monthly_kpis.csv', index=False)
    segments.to_csv(REPORTS / 'segment_kpis.csv', index=False)
    roll.to_csv(REPORTS / 'roll_rates.csv')
    pd_backtest(accounts, history).to_csv(REPORTS / 'pd_backtest.csv', index=False)
    curves = vintage_curves(accounts, history)
    curves.to_csv(REPORTS / 'vintage_curves.csv', index=False)
    mob12 = vintage_comparison(curves, accounts)
    mob12.to_csv(REPORTS / 'vintage_mob12.csv', index=False)
    statistic, df, p_value = homogeneity_test(mob12.defaults, mob12.loans)
    pd.DataFrame([{
        'months_on_book': 12, 'vintages': len(mob12), 'loans': int(mob12.loans.sum()),
        'defaults': int(mob12.defaults.sum()),
        'pooled_rate': mob12.defaults.sum() / mob12.loans.sum(),
        'chi2': statistic, 'df': df, 'p_value': p_value,
    }]).to_csv(REPORTS / 'vintage_test.csv', index=False)
    if dashboard:
        make_dashboard(monthly, segments, roll, latest)

    print(f'Generated {len(accounts):,} synthetic loans, {len(snapshots):,} monthly records '
          f'in 2025 and {len(history):,} records since origination')
    print(f'Latest period: {monthly.month.iloc[-1]}, '
          f'30+ DPD: {monthly.dq30_pct.iloc[-1]:.2f}%, '
          f'ECL proxy: {monthly.illustrative_ecl.iloc[-1]:,.0f}')
    if dashboard:
        print(f'Open report: {REPORTS / "dashboard.html"}')


if __name__ == '__main__':
    main()
