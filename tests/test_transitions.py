"""Delinquency transition rules for the synthetic portfolio.

These tests encode how days past due (DPD) can move between monthly
snapshots. They are written before the fix: on the original generator the
first three tests fail, which is the point.

Rules
-----
1. Every loan is current (0 DPD) in its origination month (months on book 0),
   so its second month can show at most 30 DPD.
2. DPD can rise by at most one bucket (30 days) per month. A loan cannot
   go from 0 to 60, 0 to 90 or 30 to 90 in a single month.
3. 90+ DPD is treated as default and is absorbing: once a loan reaches
   90, it stays at 90 for every later month in the window.
4. The simulation must still produce delinquency and cures, so the rules
   cannot be satisfied by simply removing all movement.
"""
import pandas as pd
import pytest

from src.pipeline import generate, generate_history


@pytest.fixture(scope="module")
def transitions():
    """One row per loan and month since origination, with the previous month's DPD."""
    _, history = generate_history()
    s = history.sort_values(["loan_id", "month"]).copy()
    s["prev_dpd"] = s.groupby("loan_id").dpd.shift()
    return s


def test_loans_start_current_at_origination(transitions):
    assert transitions[transitions.months_on_book == 0].dpd.eq(0).all()
    second = transitions[transitions.months_on_book == 1]
    too_high = second[second.dpd > 30]
    assert too_high.empty, (
        f"{len(too_high)} loans are above 30 DPD one month after origination; "
        f"DPD values seen: {sorted(too_high.dpd.unique())}"
    )


def test_review_window_is_the_2025_part_of_the_history():
    loans, history = generate_history()
    _, snapshots = generate()
    assert set(snapshots.month) == {f"2025-{m:02}" for m in range(1, 13)}
    expected = history[history.month >= "2025-01"].drop(columns="months_on_book")
    pd.testing.assert_frame_equal(
        snapshots.sort_values(["loan_id", "month"]).reset_index(drop=True),
        expected.sort_values(["loan_id", "month"]).reset_index(drop=True),
    )
    assert loans.origination_date.min() == "2023-01"
    assert loans.origination_date.max() == "2024-12"


def test_dpd_rises_at_most_one_bucket_per_month(transitions):
    pairs = transitions.dropna(subset=["prev_dpd"])
    jumps = pairs[pairs.dpd - pairs.prev_dpd > 30]
    counts = jumps.groupby(["prev_dpd", "dpd"]).size().to_dict()
    assert jumps.empty, f"Impossible one-month DPD jumps (from, to): count = {counts}"


def test_default_is_absorbing(transitions):
    pairs = transitions.dropna(subset=["prev_dpd"])
    left_default = pairs[(pairs.prev_dpd >= 90) & (pairs.dpd < 90)]
    counts = left_default.dpd.value_counts().to_dict()
    assert left_default.empty, (
        f"{len(left_default)} transitions leave 90+ DPD; new DPD: count = {counts}"
    )


def test_transitions_are_not_degenerate(transitions):
    pairs = transitions.dropna(subset=["prev_dpd"])
    seen = set(zip(pairs.prev_dpd.astype(int), pairs.dpd.astype(int)))
    required = {(0, 30), (30, 60), (60, 90), (30, 0)}
    missing = required - seen
    assert not missing, f"Expected transitions never occur: {sorted(missing)}"
