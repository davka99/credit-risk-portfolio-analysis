from src.pipeline import generate,generate_history,review_window,validate,analyze

def test_keys_and_balances():
    loans,snapshots=generate(n=80)
    validate(loans,snapshots)
    assert len(snapshots)==960
    assert snapshots.ead.min()>=0

def test_roll_rows_sum_to_100():
    loans,snapshots=generate(n=400)
    monthly,segments,roll,latest=analyze(loans,snapshots)
    assert (abs(roll.sum(axis=1)-100)<1e-8).all()
    assert monthly.dq30_pct.between(0,100).all()
    assert monthly.exposure.gt(0).all()
    assert segments.exposure.sum()>0

def test_deterministic_generation():
    a,b=generate(n=25)
    c,d=generate(n=25)
    assert a.equals(c) and b.equals(d)

def test_history_contracts():
    loans,history=generate_history(n=200)
    snapshots=review_window(history)
    validate(loans,snapshots,history)
    assert history.months_on_book.ge(0).all()
    assert history.month.min()>='2023-01' and history.month.max()=='2025-12'
    # Youngest loans (December 2024) have 12 months on book in December 2025.
    assert history.groupby('loan_id').months_on_book.max().between(12,35).all()
