"""Segment-specific roll and cure rates: simulation rules, calculations and README numbers."""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import pipeline
from src.pipeline import SEGMENTS, TRANSITIONS, generate
from src.segment_rolls import (
    chi2_sf_even,
    homogeneity_test,
    segment_roll_rates,
    simulated_power,
    wilson,
)

ROOT = Path(__file__).resolve().parents[1]


def _panel(rows):
    """Build (loans, snapshots) from {loan_id: (segment, [dpd per month])}."""
    loans = pd.DataFrame({'loan_id': list(rows), 'segment': [r[0] for r in rows.values()]})
    records = [
        (loan_id, f'2025-{m + 1:02d}', dpd)
        for loan_id, (_, path) in rows.items()
        for m, dpd in enumerate(path)
    ]
    return loans, pd.DataFrame(records, columns=['loan_id', 'month', 'dpd'])


def test_known_answer_counts_and_rates():
    loans, snapshots = _panel({
        1: ('Prime', [0, 30, 0, 0]),          # 30 -> cure
        2: ('Prime', [30, 30, 60, 0]),        # 30 -> stay, 30 -> roll, 60 -> cure
        3: ('Subprime', [30, 60, 90, 90]),    # 30 -> roll, 60 -> roll (default)
        4: ('Near-prime', [0, 0, 0, 30]),     # ends in 30-59: no next month, not counted
    })
    rates = segment_roll_rates(loans, snapshots).set_index(['from_bucket', 'segment', 'outcome'])
    assert rates.loc[('30-59', 'Prime', 'cure'), 'transitions'] == 1
    assert rates.loc[('30-59', 'Prime', 'stay'), 'transitions'] == 1
    assert rates.loc[('30-59', 'Prime', 'roll'), 'transitions'] == 1
    assert rates.loc[('30-59', 'Prime', 'cure'), 'month_pairs'] == 3
    assert rates.loc[('30-59', 'Prime', 'cure'), 'loans'] == 2
    assert rates.loc[('30-59', 'Prime', 'roll'), 'rate'] == pytest.approx(1 / 3)
    assert rates.loc[('60-89', 'Prime', 'cure'), 'rate'] == 1
    assert rates.loc[('60-89', 'Subprime', 'roll'), 'rate'] == 1
    assert rates.loc[('30-59', 'Near-prime', 'cure'), 'month_pairs'] == 0


def test_rejects_impossible_transition():
    loans, snapshots = _panel({1: ('Prime', [30, 90])})
    with pytest.raises(ValueError):
        segment_roll_rates(loans, snapshots)


def test_wilson_known_values():
    low, high = wilson(0, 10)
    assert low == pytest.approx(0, abs=1e-12) and high == pytest.approx(0.2775, abs=1e-4)
    low, high = wilson(5, 10)  # symmetric around 0.5
    assert low == pytest.approx(0.2366, abs=1e-4) and high == pytest.approx(0.7634, abs=1e-4)


def test_chi2_tail_known_values():
    assert chi2_sf_even(5.991465, 2) == pytest.approx(0.05, abs=1e-6)
    assert chi2_sf_even(9.487729, 4) == pytest.approx(0.05, abs=1e-6)
    assert chi2_sf_even(0, 4) == pytest.approx(1)
    with pytest.raises(ValueError):
        chi2_sf_even(1, 3)


def test_homogeneity_test_hand_calculated():
    # Identical outcome mix in every segment -> chi-square 0, p 1.
    rows = []
    for segment in SEGMENTS:
        for outcome, k in zip(['cure', 'stay', 'roll'], [10, 20, 10]):
            rows.append({'from_bucket': '30-59', 'segment': segment, 'outcome': outcome,
                         'transitions': k})
    result = homogeneity_test(pd.DataFrame(rows)).iloc[0]
    assert result.chi2 == pytest.approx(0) and result.p_value == pytest.approx(1)
    assert result.df == 4 and result.month_pairs == 120


def test_homogeneity_test_matches_scipy():
    stats = pytest.importorskip('scipy.stats')
    rates = pd.read_csv(ROOT / 'reports/segment_roll_rates.csv')
    ours = homogeneity_test(rates).set_index('from_bucket')
    for bucket, group in rates.groupby('from_bucket'):
        table = group.pivot(index='segment', columns='outcome', values='transitions')
        chi2, p, df, _ = stats.chi2_contingency(table.to_numpy(), correction=False)
        assert ours.loc[bucket, 'chi2'] == pytest.approx(chi2)
        assert ours.loc[bucket, 'p_value'] == pytest.approx(p)
        assert ours.loc[bucket, 'df'] == df


def test_power_extremes():
    same = {s: (.2, .5, .3) for s in SEGMENTS}
    # No true difference: rejection rate is the size of the test, about 5 %.
    assert simulated_power(same, {s: 300 for s in SEGMENTS}, sims=2000) == pytest.approx(.05, abs=.02)
    apart = {'Prime': (.6, .3, .1), 'Near-prime': (.2, .5, .3), 'Subprime': (.05, .35, .6)}
    assert simulated_power(apart, {s: 300 for s in SEGMENTS}, sims=500) == 1


def test_probabilities_are_valid_and_ordered():
    for t in TRANSITIONS.values():
        assert t['roll_30_60'] + t['cure'] <= 1 and t['roll_60_90'] + t['cure'] <= 1
    order = [TRANSITIONS[s] for s in SEGMENTS]
    assert all(a['cure'] > b['cure'] for a, b in zip(order, order[1:]))
    for key in ('roll_30_60', 'roll_60_90'):
        assert all(a[key] < b[key] for a, b in zip(order, order[1:]))


def test_near_prime_paths_unchanged_by_segment_rates(monkeypatch):
    """The segment table does not consume random draws: with every segment on the
    Near-prime rates (the old common rates), Near-prime loans follow the same paths."""
    loans, snapshots = generate(n=400)
    common = {s: dict(TRANSITIONS['Near-prime']) for s in SEGMENTS}
    monkeypatch.setattr(pipeline, 'TRANSITIONS', common)
    loans_common, snapshots_common = generate(n=400)
    assert loans.equals(loans_common)
    near = loans.loan_id[loans.segment == 'Near-prime']
    a = snapshots[snapshots.loan_id.isin(near)].reset_index(drop=True)
    b = snapshots_common[snapshots_common.loan_id.isin(near)].reset_index(drop=True)
    assert a.equals(b)
    assert not snapshots.equals(snapshots_common)


def test_onset_scale_keeps_segment_default_rates(monkeypatch):
    """The onset scale offsets the segment roll and cure rates: with 60,000 loans, each
    segment's 12-month default rate is within 10 % of the rate under the old common
    transition rates (same seed, so the comparison shares its random numbers)."""
    loans, snapshots = generate(n=60000)
    new = pipeline.pd_backtest(loans, snapshots).set_index('segment').observed_default_rate
    common = {s: dict(TRANSITIONS['Near-prime']) for s in SEGMENTS}
    monkeypatch.setattr(pipeline, 'TRANSITIONS', common)
    loans, snapshots = generate(n=60000)
    old = pipeline.pd_backtest(loans, snapshots).set_index('segment').observed_default_rate
    for segment in SEGMENTS:
        assert new[segment] / old[segment] == pytest.approx(1, abs=.10), segment


def test_large_sample_recovers_set_probabilities():
    """With 20,000 loans every estimated rate is within 3.29 standard errors (99.9 %)
    of the probability set in the simulation."""
    loans, snapshots = generate(n=20000)
    rates = segment_roll_rates(loans, snapshots)
    for row in rates.itertuples():
        t = TRANSITIONS[row.segment]
        roll = t['roll_30_60'] if row.from_bucket == '30-59' else t['roll_60_90']
        expected = {'cure': t['cure'], 'roll': roll, 'stay': 1 - t['cure'] - roll}[row.outcome]
        se = np.sqrt(expected * (1 - expected) / row.month_pairs)
        assert abs(row.rate - expected) < 3.29 * se, row


def test_rates_sum_to_one_and_match_sql():
    loans, snapshots = generate()
    rates = segment_roll_rates(loans, snapshots)
    sums = rates.groupby(['from_bucket', 'segment']).rate.sum()
    assert np.allclose(sums, 1)
    queries = [q for q in (ROOT / 'sql/portfolio_analysis.sql').read_text().split(';')
               if 'segment_roll_rate' in q]
    assert len(queries) == 1
    with sqlite3.connect(':memory:') as con:
        loans.to_sql('loans', con, index=False)
        snapshots.to_sql('snapshots', con, index=False)
        sql = pd.read_sql_query(queries[0], con).set_index(['from_bucket', 'segment'])
    wide = rates.pivot_table(index=['from_bucket', 'segment'], columns='outcome', values='rate')
    for key, row in wide.iterrows():
        assert sql.loc[key, 'cure_rate'] == pytest.approx(row['cure'], abs=5e-7)
        assert sql.loc[key, 'stay_rate'] == pytest.approx(row['stay'], abs=5e-7)
        assert sql.loc[key, 'segment_roll_rate'] == pytest.approx(row['roll'], abs=5e-7)


def test_reports_match_a_fresh_run():
    loans, snapshots = generate()
    rates, test = pipeline.segment_roll_analysis(loans, snapshots)
    saved = pd.read_csv(ROOT / 'reports/segment_roll_rates.csv')
    pd.testing.assert_frame_equal(rates.reset_index(drop=True), saved, check_dtype=False)
    saved_test = pd.read_csv(ROOT / 'reports/segment_roll_test.csv')
    pd.testing.assert_frame_equal(test.reset_index(drop=True), saved_test, check_dtype=False)


def test_readme_numbers_match_reports():
    readme = (ROOT / 'README.md').read_text(encoding='utf8')
    rates = pd.read_csv(ROOT / 'reports/segment_roll_rates.csv').set_index(
        ['from_bucket', 'segment', 'outcome'])
    test = pd.read_csv(ROOT / 'reports/segment_roll_test.csv').set_index('from_bucket')

    def pct(bucket, segment, outcome):
        r = rates.loc[(bucket, segment, outcome)]
        return f'{r.rate * 100:.0f}% ({r.ci95_low * 100:.0f}–{r.ci95_high * 100:.0f})'

    for bucket, segment, outcome in [('30-59', 'Prime', 'cure'), ('30-59', 'Near-prime', 'cure'),
                                     ('30-59', 'Subprime', 'cure')]:
        assert pct(bucket, segment, outcome) in readme
    for (bucket, segment, outcome) in [('60-89', 'Prime', 'roll'), ('60-89', 'Subprime', 'roll')]:
        assert pct(bucket, segment, outcome) in readme
    for bucket in ('30-59', '60-89'):
        row = test.loc[bucket]
        assert f'χ²(4) = {row.chi2:.1f}' in readme
        p_text = 'p < 0.001' if row.p_value < .001 else f'p = {row.p_value:.3f}'
        assert p_text in readme
    assert f"{test.loc['60-89', 'power_at_set_rates'] * 100:.0f}% power" in readme
    pairs = rates.loc['60-89'].month_pairs
    assert f'With {pairs.min()}–{pairs.max()} month pairs per segment' in readme
