"""Roll and cure rates per risk segment, with uncertainty.

For every loan-month in 30-59 or 60-89 DPD, the next month's bucket is one of three
outcomes: cure (back to current), stay (same bucket) or roll (one bucket worse; from
60-89 that is default). The rates are account-weighted and pooled over all month pairs
of 2025.

Uncertainty: 95 % Wilson intervals per rate, and one Pearson chi-square test per
starting bucket of whether the outcome mix is the same in all three segments
(3 segments x 3 outcomes, 4 degrees of freedom). The p-value uses the closed-form
chi-square tail for even degrees of freedom, so the pipeline needs no SciPy.

A loan can contribute several month pairs. Under the simulation's first-order Markov
rules, the next bucket depends only on the current bucket and segment, so the counts
from one bucket are multinomial and the intervals are valid. Real data with loan-level
heterogeneity would need loan-clustered intervals.
"""
from math import exp, factorial

import numpy as np
import pandas as pd

SEGMENTS = ['Prime', 'Near-prime', 'Subprime']
OUTCOMES = ['cure', 'stay', 'roll']
FROM_BUCKETS = {'30-59': 30, '60-89': 60}
Z95 = 1.959964


def wilson(k, n, z=Z95):
    """95 % Wilson score interval for k successes out of n trials."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centre - half, centre + half


def chi2_sf_even(x, df):
    """Upper tail P(X > x) of a chi-square distribution with an even number of df."""
    if df <= 0 or df % 2:
        raise ValueError('closed form needs a positive even number of degrees of freedom')
    half = x / 2
    return exp(-half) * sum(half**k / factorial(k) for k in range(df // 2))


def transition_pairs(accounts, snapshots):
    """One row per loan and consecutive month pair that starts in 30-59 or 60-89 DPD."""
    s = snapshots.sort_values(['loan_id', 'month'])[['loan_id', 'month', 'dpd']].copy()
    s['next_dpd'] = s.groupby('loan_id').dpd.shift(-1)
    s = s.dropna(subset=['next_dpd'])
    s = s[s.dpd.isin(FROM_BUCKETS.values())]
    s = s.merge(accounts[['loan_id', 'segment']], on='loan_id', validate='many_to_one')
    s['outcome'] = np.select(
        [s.next_dpd == 0, s.next_dpd == s.dpd, s.next_dpd == s.dpd + 30],
        OUTCOMES,
        default='other',
    )
    if (s.outcome == 'other').any():
        raise ValueError('transition outside cure/stay/roll; check the one-bucket rule')
    s['from_bucket'] = s.dpd.map({v: k for k, v in FROM_BUCKETS.items()})
    return s


def segment_roll_rates(accounts, snapshots):
    """Cure, stay and roll rates per starting bucket and segment, with Wilson intervals.

    Returns one row per starting bucket, segment and outcome.
    """
    pairs = transition_pairs(accounts, snapshots)
    counts = (
        pairs.groupby(['from_bucket', 'segment', 'outcome']).size()
        .reindex(pd.MultiIndex.from_product([list(FROM_BUCKETS), SEGMENTS, OUTCOMES],
                                            names=['from_bucket', 'segment', 'outcome']),
                 fill_value=0)
        .rename('transitions')
        .reset_index()
    )
    counts['month_pairs'] = counts.groupby(['from_bucket', 'segment']).transitions.transform('sum')
    loans = pairs.groupby(['from_bucket', 'segment']).loan_id.nunique().rename('loans')
    counts = counts.merge(loans, left_on=['from_bucket', 'segment'], right_index=True,
                          how='left')
    counts['loans'] = counts.loans.fillna(0).astype(int)
    with np.errstate(divide='ignore', invalid='ignore'):  # no month pairs -> NaN
        counts['rate'] = counts.transitions / counts.month_pairs
        counts['ci95_low'], counts['ci95_high'] = wilson(counts.transitions, counts.month_pairs)
    return counts[['from_bucket', 'segment', 'outcome', 'transitions', 'month_pairs', 'loans',
                   'rate', 'ci95_low', 'ci95_high']]


def homogeneity_test(rates):
    """Pearson chi-square test per starting bucket: same outcome mix in every segment?"""
    rows = []
    for bucket, group in rates.groupby('from_bucket', sort=False):
        table = group.pivot(index='segment', columns='outcome', values='transitions')
        table = table.loc[SEGMENTS, OUTCOMES].to_numpy(dtype=float)
        expected = table.sum(axis=1, keepdims=True) * table.sum(axis=0) / table.sum()
        statistic = float(((table - expected) ** 2 / expected).sum())
        df = (table.shape[0] - 1) * (table.shape[1] - 1)
        rows.append({
            'from_bucket': bucket,
            'month_pairs': int(table.sum()),
            'chi2': statistic,
            'df': df,
            'p_value': chi2_sf_even(statistic, df),
            'min_expected': float(expected.min()),
        })
    return pd.DataFrame(rows)


def simulated_power(probabilities, month_pairs, sims=5000, alpha=.05, seed=990903):
    """Share of simulated samples in which the chi-square test rejects at ``alpha``.

    ``probabilities`` maps segment -> (cure, stay, roll); ``month_pairs`` maps segment -> n.
    Answers: if the true rates were these, how often would a sample of this size show a
    significant segment difference?
    """
    rng = np.random.default_rng(seed)
    probs = np.array([probabilities[s] for s in SEGMENTS], dtype=float)
    sizes = np.array([month_pairs[s] for s in SEGMENTS])
    rejections = 0
    for _ in range(sims):
        table = np.array([rng.multinomial(n, p) for n, p in zip(sizes, probs)], dtype=float)
        cols = table.sum(axis=0)
        keep = cols > 0  # an outcome never observed carries no information
        table = table[:, keep]
        expected = table.sum(axis=1, keepdims=True) * table.sum(axis=0) / table.sum()
        statistic = ((table - expected) ** 2 / expected).sum()
        df = (table.shape[0] - 1) * (table.shape[1] - 1)
        if df and df % 2 == 0 and chi2_sf_even(statistic, df) < alpha:
            rejections += 1
    return rejections / sims
