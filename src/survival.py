"""Time to default (90+ DPD) per risk segment: Kaplan-Meier and log-rank tests.

Time is counted in months since the start of the observation window (January 2025 = 1),
not months on book: the simulation starts every loan as current in January 2025,
whatever its origination month. A loan's event time is the first month-end at 90+ DPD.
Loans that never reach 90+ are censored at month 12 (end of the window); there is no
other censoring, because the simulation has no prepayment or write-off.

The estimators are written out in NumPy so that the pipeline needs no extra
dependency and every step is visible. The tests cross-check them against lifelines.
"""
from math import erfc, exp, sqrt

import numpy as np
import pandas as pd

Z95 = 1.959964
DEFAULT_DPD = 90


def time_to_default(accounts, snapshots):
    """One row per loan: ``segment``, ``duration`` (months) and ``event`` (1 = reached 90+).

    Requires the full monthly panel: every loan observed in every month of the window.
    """
    months = sorted(snapshots.month.unique())
    index = {m: i + 1 for i, m in enumerate(months)}
    t = snapshots.month.map(index)
    first_default = t.where(snapshots.dpd >= DEFAULT_DPD).groupby(snapshots.loan_id).min()
    out = accounts[['loan_id', 'segment']].merge(
        first_default.rename('default_month'), left_on='loan_id', right_index=True,
        how='left', validate='one_to_one',
    )
    out['event'] = out.default_month.notna().astype(int)
    out['duration'] = out.default_month.fillna(len(months)).astype(int)
    return out[['loan_id', 'segment', 'duration', 'event']]


def kaplan_meier(duration, event, z=Z95):
    """Kaplan-Meier survival with a 95% log(-log) Greenwood interval.

    Returns one row per distinct observed time with columns ``time``, ``at_risk``,
    ``events``, ``censored``, ``survival``, ``ci_low`` and ``ci_high``. The interval is
    the "exponential Greenwood" interval (the lifelines default), which stays inside
    [0, 1]. Where survival is 1 (no events yet), the interval is [1, 1].
    """
    duration = np.asarray(duration)
    event = np.asarray(event).astype(bool)
    times = np.unique(duration)
    at_risk = np.array([(duration >= t).sum() for t in times])
    events = np.array([((duration == t) & event).sum() for t in times])
    censored = np.array([((duration == t) & ~event).sum() for t in times])

    survival = np.cumprod(1 - events / at_risk)
    with np.errstate(divide='ignore', invalid='ignore'):
        greenwood = np.cumsum(np.where(events > 0, events / (at_risk * (at_risk - events)), 0))
        log_s = np.log(survival)
        se_loglog = np.sqrt(greenwood) / np.abs(log_s)
        low = np.exp(-np.exp(np.log(-log_s) + z * se_loglog))
        high = np.exp(-np.exp(np.log(-log_s) - z * se_loglog))
    no_event = greenwood == 0
    low = np.where(no_event, 1.0, low)
    high = np.where(no_event, 1.0, high)
    return pd.DataFrame({
        'time': times, 'at_risk': at_risk, 'events': events, 'censored': censored,
        'survival': survival, 'ci_low': low, 'ci_high': high,
    })


def chi2_sf(x, df):
    """Upper tail of the chi-square distribution for df = 1 or 2 (closed form)."""
    if df == 1:
        return erfc(sqrt(x / 2))
    if df == 2:
        return exp(-x / 2)
    raise ValueError('chi2_sf is implemented for df = 1 and df = 2 only')


def logrank_test(duration, event, group):
    """Log-rank test that all groups share one survival curve.

    Uses the hypergeometric variance with the tie correction (n - d) / (n - 1), which
    matters here because time is monthly and many loans default in the same month.
    Returns ``(statistic, df, p_value, table)``, where ``table`` holds observed and
    expected events per group.
    """
    duration = np.asarray(duration)
    event = np.asarray(event).astype(bool)
    group = np.asarray(group)
    labels = list(pd.unique(group))
    k = len(labels)
    observed = np.zeros(k)
    expected = np.zeros(k)
    variance = np.zeros((k, k))
    for t in np.unique(duration[event]):
        at_risk_mask = duration >= t
        n_j = np.array([(at_risk_mask & (group == g)).sum() for g in labels], dtype=float)
        d_j = np.array([((duration == t) & event & (group == g)).sum() for g in labels],
                       dtype=float)
        n, d = n_j.sum(), d_j.sum()
        observed += d_j
        expected += d * n_j / n
        if n > 1:
            share = n_j / n
            variance += d * (n - d) / (n - 1) * (np.diag(share) - np.outer(share, share))
    diff = (observed - expected)[:-1]
    statistic = float(diff @ np.linalg.solve(variance[:-1, :-1], diff))
    df = k - 1
    table = pd.DataFrame({'group': labels, 'observed': observed, 'expected': expected})
    return statistic, df, chi2_sf(statistic, df), table


def holm(p_values):
    """Holm step-down adjustment for a family of p-values (keeps the input order)."""
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    m = len(p)
    adjusted = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adjusted[i] = running
    return adjusted


def survival_by_segment(accounts, snapshots, segments):
    """Kaplan-Meier curve per segment on a complete monthly grid (months 0-12).

    ``cum_default`` = 1 - survival is the cumulative share of loans that have reached
    90+ DPD by the end of each month; its interval is the survival interval mirrored.
    """
    data = time_to_default(accounts, snapshots)
    horizon = int(data.duration.max())
    rows = []
    for segment in segments:
        part = data[data.segment == segment]
        km = kaplan_meier(part.duration, part.event).set_index('time')
        grid = pd.DataFrame(index=pd.RangeIndex(0, horizon + 1, name='month'))
        grid['segment'] = segment
        # Number at risk at the start of each month, events during it.
        grid['at_risk'] = [int((part.duration >= max(m, 1)).sum()) for m in grid.index]
        grid['events'] = km.events.reindex(grid.index, fill_value=0).astype(int)
        for col in ('survival', 'ci_low', 'ci_high'):
            grid[col] = km[col].reindex(grid.index)
        grid.loc[0, ['survival', 'ci_low', 'ci_high']] = 1.0
        grid[['survival', 'ci_low', 'ci_high']] = grid[['survival', 'ci_low', 'ci_high']].ffill()
        rows.append(grid.reset_index())
    out = pd.concat(rows, ignore_index=True)
    out['cum_default'] = 1 - out.survival
    out['cum_default_ci_low'] = 1 - out.ci_high
    out['cum_default_ci_high'] = 1 - out.ci_low
    return out


def logrank_by_segment(accounts, snapshots, segments):
    """Overall log-rank test across segments, then pairwise tests with Holm adjustment."""
    data = time_to_default(accounts, snapshots)
    stat, df, p, _ = logrank_test(data.duration, data.event, data.segment)
    rows = [{'comparison': 'All segments', 'statistic': stat, 'df': df, 'p_value': p}]
    pairs = [(a, b) for i, a in enumerate(segments) for b in segments[i + 1:]]
    for a, b in pairs:
        part = data[data.segment.isin([a, b])]
        stat, df, p, _ = logrank_test(part.duration, part.event, part.segment)
        rows.append({'comparison': f'{a} vs {b}', 'statistic': stat, 'df': df, 'p_value': p})
    out = pd.DataFrame(rows)
    out['p_holm'] = np.nan
    out.loc[1:, 'p_holm'] = holm(out.p_value.iloc[1:])
    return out
