"""Balance (EAD proxy) rules for the synthetic portfolio.

1. A loan that misses a payment does not amortize: when DPD rises, the
   balance is the same as the month before.
2. A defaulted loan (90+ DPD) stops paying, so its balance is frozen.
3. A loan that is current in two consecutive months pays its installment,
   so its balance falls.
4. Balances are never negative and never exceed the opening balance.
5. In the origination month the balance equals the opening balance.

The rules are checked on the full history from origination to December 2025.
"""
import numpy as np
import pytest

from src.pipeline import generate_history


@pytest.fixture(scope="module")
def panel():
    loans, history = generate_history()
    s = history.sort_values(["loan_id", "month"]).merge(
        loans[["loan_id", "opening_balance"]], on="loan_id"
    )
    s["prev_dpd"] = s.groupby("loan_id").dpd.shift()
    s["prev_ead"] = s.groupby("loan_id").ead.shift()
    return s


@pytest.fixture(scope="module")
def pairs(panel):
    return panel.dropna(subset=["prev_dpd"])


def test_origination_balance_is_opening_balance(panel):
    first = panel[panel.months_on_book == 0]
    assert first.loan_id.is_unique and len(first) == panel.loan_id.nunique()
    np.testing.assert_allclose(first.ead, first.opening_balance)


def test_no_amortization_when_a_payment_is_missed(pairs):
    missed = pairs[pairs.dpd > pairs.prev_dpd]
    assert not missed.empty
    np.testing.assert_allclose(missed.ead, missed.prev_ead)


def test_defaulted_balance_is_frozen(pairs):
    defaulted = pairs[(pairs.prev_dpd >= 90) & (pairs.dpd >= 90)]
    assert not defaulted.empty
    np.testing.assert_allclose(defaulted.ead, defaulted.prev_ead)


def test_current_loans_amortize(pairs):
    current = pairs[(pairs.prev_dpd == 0) & (pairs.dpd == 0)]
    assert (current.ead < current.prev_ead).all()


def test_balances_within_bounds(panel):
    assert (panel.ead >= 0).all()
    assert (panel.ead <= panel.opening_balance + 0.01).all()
