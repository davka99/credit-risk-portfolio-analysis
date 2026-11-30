"""Time to 90+ DPD: Kaplan-Meier, log-rank tests and the README figures built on them."""
from math import erfc, sqrt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.pipeline import SEGMENTS, generate, pd_backtest
from src.survival import (
    chi2_sf,
    holm,
    kaplan_meier,
    logrank_by_segment,
    logrank_test,
    survival_by_segment,
    time_to_default,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def portfolio():
    return generate()


def test_time_to_default_first_month_at_90_and_censoring_at_window_end():
    loans = pd.DataFrame({'loan_id': [1, 2, 3], 'segment': ['Prime'] * 3})
    months = ['2025-01', '2025-02', '2025-03', '2025-04']
    snapshots = pd.DataFrame({
        'loan_id': np.repeat([1, 2, 3], 4),
        'month': months * 3,
        'dpd': [30, 60, 90, 90,   # defaults in month 3 and stays there
                30, 0, 30, 60,    # cures, relapses, never reaches 90
                0, 0, 0, 0],      # always current
    })
    out = time_to_default(loans, snapshots).set_index('loan_id')
    assert out.loc[1, 'duration'] == 3 and out.loc[1, 'event'] == 1
    assert out.loc[2, 'duration'] == 4 and out.loc[2, 'event'] == 0
    assert out.loc[3, 'duration'] == 4 and out.loc[3, 'event'] == 0


def test_kaplan_meier_known_values():
    # Hand calculation: S(1)=5/6, S(2)=5/6*4/5, S(3)=S(2)*2/3, S(4)=S(3)*1/2.
    km = kaplan_meier([1, 2, 2, 3, 4, 4], [1, 1, 0, 1, 0, 1]).set_index('time')
    assert km.at_risk.tolist() == [6, 5, 3, 2]
    assert km.survival.tolist() == pytest.approx([5 / 6, 2 / 3, 4 / 9, 2 / 9])
    # Exponential Greenwood interval at t = 1: Var = 1 / (6 * 5).
    s, v = 5 / 6, 1 / 30
    se = sqrt(v) / abs(np.log(s))
    assert km.loc[1, 'ci_low'] == pytest.approx(np.exp(-np.exp(np.log(-np.log(s)) + 1.959964 * se)))
    assert km.loc[1, 'ci_high'] == pytest.approx(np.exp(-np.exp(np.log(-np.log(s)) - 1.959964 * se)))
    assert (km.ci_low <= km.survival).all() and (km.survival <= km.ci_high).all()


def test_logrank_known_value_with_ties():
    # Hand calculation for group A = {1, 2, 3}, group B = {2, 3, 4}, all events.
    # O_A - E_A = 3 - (1/2 + 4/5 + 2/3); V = 1/4 + 9/25 + 2/9 (tie-corrected).
    stat, df, p, table = logrank_test([1, 2, 3, 2, 3, 4], [1] * 6, list('AAABBB'))
    o_minus_e = 3 - (1 / 2 + 4 / 5 + 2 / 3)
    expected_stat = o_minus_e**2 / (1 / 4 + 9 / 25 + 2 / 9)
    assert df == 1
    assert stat == pytest.approx(expected_stat)
    assert p == pytest.approx(erfc(sqrt(expected_stat / 2)))
    assert table.observed.sum() == pytest.approx(table.expected.sum())


def test_chi2_sf_and_holm_known_values():
    assert chi2_sf(3.841459, 1) == pytest.approx(0.05, abs=1e-6)
    assert chi2_sf(5.991465, 2) == pytest.approx(0.05, abs=1e-6)
    assert holm([0.01, 0.04, 0.03]).tolist() == pytest.approx([0.03, 0.06, 0.06])


def test_km_at_month_12_equals_backtest_default_rate(portfolio):
    # Only administrative censoring at month 12, so 1 - S(12) is the observed default rate.
    loans, snapshots = portfolio
    km = survival_by_segment(loans, snapshots, SEGMENTS)
    end = km[km.month == 12].set_index('segment').cum_default
    backtest = pd_backtest(loans, snapshots).set_index('segment').observed_default_rate
    for segment in SEGMENTS:
        assert end[segment] == pytest.approx(backtest[segment], abs=1e-12)


def test_survival_curves_are_monotone_and_start_at_one(portfolio):
    loans, snapshots = portfolio
    km = survival_by_segment(loans, snapshots, SEGMENTS)
    for _, part in km.groupby('segment'):
        assert part.survival.iloc[0] == 1
        assert (part.survival.diff().dropna() <= 1e-12).all()
        assert (part.cum_default_ci_low <= part.cum_default + 1e-12).all()
        assert (part.cum_default <= part.cum_default_ci_high + 1e-12).all()
        # A loan needs three months to move from current to 90+ (one bucket per month).
        assert part.loc[part.month < 3, 'events'].sum() == 0
    assert km.groupby('segment').events.sum().sum() == time_to_default(loans, snapshots).event.sum()


def test_matches_lifelines(portfolio):
    lifelines = pytest.importorskip('lifelines')
    from lifelines.statistics import logrank_test as ll_logrank
    from lifelines.statistics import multivariate_logrank_test

    loans, snapshots = portfolio
    data = time_to_default(loans, snapshots)
    for segment in SEGMENTS:
        part = data[data.segment == segment]
        ours = kaplan_meier(part.duration, part.event).set_index('time')
        kmf = lifelines.KaplanMeierFitter().fit(part.duration, part.event, label='s')
        theirs = kmf.survival_function_['s']
        ci = kmf.confidence_interval_
        for t, row in ours.iterrows():
            assert row.survival == pytest.approx(theirs.loc[t], abs=1e-10)
            if row.survival < 1:
                assert row.ci_low == pytest.approx(ci.loc[t, 's_lower_0.95'], abs=1e-6)
                assert row.ci_high == pytest.approx(ci.loc[t, 's_upper_0.95'], abs=1e-6)

    tests = logrank_by_segment(loans, snapshots, SEGMENTS).set_index('comparison')
    overall = multivariate_logrank_test(data.duration, data.segment, data.event)
    assert tests.loc['All segments', 'statistic'] == pytest.approx(overall.test_statistic, rel=1e-8)
    assert tests.loc['All segments', 'p_value'] == pytest.approx(overall.p_value, rel=1e-6)
    for a, b in [('Prime', 'Near-prime'), ('Prime', 'Subprime'), ('Near-prime', 'Subprime')]:
        x, y = data[data.segment == a], data[data.segment == b]
        result = ll_logrank(x.duration, y.duration, x.event, y.event)
        assert tests.loc[f'{a} vs {b}', 'statistic'] == pytest.approx(result.test_statistic, rel=1e-8)
        assert tests.loc[f'{a} vs {b}', 'p_value'] == pytest.approx(result.p_value, rel=1e-6)


def test_reports_match_pipeline_and_readme(portfolio):
    loans, snapshots = portfolio
    km = pd.read_csv(ROOT / 'reports/survival_km.csv')
    fresh = survival_by_segment(loans, snapshots, SEGMENTS)
    assert km.cum_default.to_numpy() == pytest.approx(fresh.cum_default.to_numpy(), abs=1e-6)
    tests = pd.read_csv(ROOT / 'reports/survival_logrank.csv').set_index('comparison')

    readme = (ROOT / 'README.md').read_text(encoding='utf8')
    by_month = km.set_index(['segment', 'month'])
    for segment in SEGMENTS:
        for month in (6, 12):
            row = by_month.loc[(segment, month)]
            text = (f'{row.cum_default * 100:.1f}% '
                    f'({row.cum_default_ci_low * 100:.1f}–{row.cum_default_ci_high * 100:.1f})')
            assert text in readme, f'{segment} month {month}: {text} missing from README'
    overall = tests.loc['All segments']
    assert f'χ²(2) = {overall.statistic:.1f}' in readme
    near_sub = tests.loc['Near-prime vs Subprime']
    assert f'χ²(1) = {near_sub.statistic:.1f}' in readme
    assert f'p = {near_sub.p_value:.3f}' in readme
