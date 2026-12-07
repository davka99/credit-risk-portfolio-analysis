"""Vintage analysis: cumulative default rate by months on book per origination quarter."""
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from src.pipeline import (
    chi2_sf, generate_history, homogeneity_test, vintage_comparison, vintage_curves,
    wilson_interval,
)

ROOT = Path(__file__).resolve().parents[1]


def _tiny():
    """Two vintages; loan 3 is originated a month later, so 2024Q1 is complete to MOB 2."""
    loans = pd.DataFrame({
        "loan_id": [1, 2, 3, 4],
        "origination_date": ["2024-01", "2024-01", "2024-02", "2024-04"],
    })
    rows = [
        # loan, month, months_on_book, dpd
        (1, "2024-01", 0, 0), (1, "2024-02", 1, 30), (1, "2024-03", 2, 60), (1, "2024-04", 3, 90),
        (2, "2024-01", 0, 0), (2, "2024-02", 1, 0), (2, "2024-03", 2, 0), (2, "2024-04", 3, 0),
        (3, "2024-02", 0, 0), (3, "2024-03", 1, 30), (3, "2024-04", 2, 0),
        (4, "2024-04", 0, 0),
    ]
    history = pd.DataFrame(rows, columns=["loan_id", "month", "months_on_book", "dpd"])
    return loans, history


def test_known_answer_curves_and_complete_follow_up_only():
    curves = vintage_curves(*_tiny()).set_index(["vintage", "months_on_book"])
    # 2024Q1 has loans 1-3; loan 3 is observed to MOB 2 only, so MOB 3 is not shown.
    assert sorted(curves.loc["2024Q1"].index) == [0, 1, 2]
    assert curves.loc[("2024Q1", 2), "loans"] == 3
    assert curves.loc[("2024Q1", 2), "defaults"] == 0  # loan 1 defaults at MOB 3
    assert sorted(curves.loc["2024Q2"].index) == [0]
    assert curves.cum_default_rate.between(0, 1).all()


def test_default_is_cumulative():
    loans, history = _tiny()
    history = history[history.loan_id != 3]  # 2024Q1 complete to MOB 3 without loan 3
    curves = vintage_curves(loans[loans.loan_id != 3], history).set_index(["vintage", "months_on_book"])
    assert curves.loc[("2024Q1", 3), "cum_default_rate"] == pytest.approx(0.5)


@pytest.fixture(scope="module")
def generated():
    loans, history = generate_history()
    curves = vintage_curves(loans, history)
    return loans, history, curves


def test_generated_curves_are_monotone_and_cover_every_loan(generated):
    loans, _, curves = generated
    assert curves.vintage.nunique() == 8
    assert curves[curves.months_on_book == 0].loans.sum() == len(loans)
    assert curves[curves.months_on_book == 0].defaults.eq(0).all()
    for _, frame in curves.groupby("vintage"):
        assert frame.cum_default_rate.is_monotonic_increasing
        assert frame.loans.nunique() == 1  # same loans at every age: no censoring
    # Every vintage has at least 12 months on book, the oldest 33.
    assert curves.groupby("vintage").months_on_book.max().min() == 12
    assert curves.groupby("vintage").months_on_book.max().max() == 33
    assert (curves.ci95_low <= curves.cum_default_rate).all()
    assert (curves.cum_default_rate <= curves.ci95_high).all()


def test_mob12_matches_sql(generated):
    loans, history, curves = generated
    python = vintage_comparison(curves).set_index("vintage")
    queries = [q for q in (ROOT / "sql/portfolio_analysis.sql").read_text().split(";")
               if "cum_default_rate_mob12" in q]
    assert len(queries) == 1
    with sqlite3.connect(":memory:") as con:
        loans.to_sql("loans", con, index=False)
        history.to_sql("history", con, index=False)
        sql = pd.read_sql_query(queries[0], con).set_index("vintage")
    assert list(sql.index) == list(python.index)
    assert (sql.loans == python.loans).all()
    assert (sql.defaults == python.defaults).all()
    assert sql.cum_default_rate_mob12.to_numpy() == pytest.approx(
        python.cum_default_rate.to_numpy(), abs=5e-5)


def test_share_of_first_year_in_2025():
    curves = pd.DataFrame({"vintage": ["2023Q4", "2024Q1", "2024Q4"], "months_on_book": [12] * 3,
                           "loans": [1] * 3, "defaults": [0] * 3, "cum_default_rate": [0.0] * 3})
    share = vintage_comparison(curves).set_index("vintage").share_of_months_in_2025
    # 2023Q4: months on book 1-12 end by Dec 2024 at the latest -> 0.
    # 2024Q1: Jan/Feb/Mar originations reach months on book 12 in Jan/Feb/Mar 2025,
    #         so 1/2/3 of their first 12 months are in 2025 -> 6/36.
    # 2024Q4: Oct/Nov/Dec originations have 10/11/12 of their 12 months in 2025 -> 33/36.
    assert share["2023Q4"] == 0
    assert share["2024Q1"] == pytest.approx(6 / 36)
    assert share["2024Q4"] == pytest.approx(33 / 36)


def test_wilson_known_values():
    low, high = wilson_interval(0, 10)
    assert low == 0 and high == pytest.approx(0.2775, abs=1e-4)
    low, high = wilson_interval(5, 10)
    assert (low, high) == pytest.approx((0.2366, 0.7634), abs=1e-4)


@pytest.mark.parametrize("x, df, expected", [
    # Reference values from scipy.stats.chi2.sf
    (3.841459, 1, 0.05),
    (5.991465, 2, 0.05),
    (0.5, 3, 0.9188914116546758),
    (10.83, 7, 0.1462081573314229),
    (20.0, 10, 0.029252688076961124),
])
def test_chi2_sf_known_values(x, df, expected):
    assert chi2_sf(x, df) == pytest.approx(expected, rel=1e-6)


def test_homogeneity_test_known_answer():
    # 2x2 table [[10, 90], [20, 80]]: Pearson chi-square without continuity correction.
    statistic, df, p = homogeneity_test([10, 20], [100, 100])
    assert df == 1
    assert statistic == pytest.approx(200 * (10 * 80 - 90 * 20) ** 2 / (100 * 100 * 30 * 170))
    assert p == pytest.approx(chi2_sf(statistic, 1))
    assert homogeneity_test([5, 5, 5], [50, 50, 50])[0] == pytest.approx(0)


def test_reports_match_readme():
    mob12 = pd.read_csv(ROOT / "reports/vintage_mob12.csv")
    test = pd.read_csv(ROOT / "reports/vintage_test.csv").iloc[0]
    readme = (ROOT / "README.md").read_text(encoding="utf8")
    low, high = mob12.cum_default_rate.min() * 100, mob12.cum_default_rate.max() * 100
    assert f"{low:.1f}%" in readme and f"{high:.1f}%" in readme
    assert f"χ²({int(test.df)}) = {test.chi2:.1f}, p = {test.p_value:.2f}" in readme
    assert f"{test.pooled_rate * 100:.1f}%" in readme
