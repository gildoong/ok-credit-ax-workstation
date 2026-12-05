"""조회 함수 검증: SQL 결과를 pandas 독립 계산과 대조한다.

'미리 검증한 SQL 함수'라는 주장의 근거가 이 테스트다.
"""
import sqlite3

import pandas as pd
import pytest

from src.ok_agent import tools as T


@pytest.fixture(scope="module")
def frames():
    con = sqlite3.connect(T.DB_PATH)
    m = pd.read_sql("SELECT * FROM loan_monthly", con)
    l = pd.read_sql("SELECT * FROM loans", con)
    b = pd.read_sql("SELECT * FROM borrowers", con)
    con.close()
    return m.merge(l, on="loan_id").merge(b, on="borrower_id"), l, b


def _pct(a, b):
    return round(100.0 * a / b, 2)


@pytest.mark.parametrize("month", ["2024-06", "2025-12", "2026-09"])
def test_portfolio_trend_matches_pandas(frames, month):
    df, _, _ = frames
    d = df[(df.month == month) & (df.is_closed == 0)]
    row = T.portfolio_trend(month, month)["rows"][0]
    assert row["n_loans"] == len(d)
    assert row["delinquency_balance_pct"] == _pct(d.loc[d.dpd >= 30, "balance"].sum(), d.balance.sum())
    assert row["delinquency_count_pct"] == _pct((d.dpd >= 30).sum(), len(d))
    npl = d.loc[d.status.isin(["고정", "회수의문", "추정손실"]), "balance"].sum()
    assert row["npl_ratio_pct"] == _pct(npl, d.balance.sum())


def test_portfolio_trend_filter_matches_pandas(frames):
    df, _, _ = frames
    d = df[(df.month == "2026-06") & (df.is_closed == 0) & (df.product_code == "P02") & (df.channel == "대출비교플랫폼")]
    row = T.portfolio_trend("2026-06", "2026-06", product="P02", channel="대출비교플랫폼")["rows"][0]
    assert row["n_loans"] == len(d)
    assert row["delinquency_balance_pct"] == _pct(d.loc[d.dpd >= 30, "balance"].sum(), d.balance.sum())


def test_segment_breakdown_matches_pandas(frames):
    df, _, _ = frames
    d = df[(df.month == "2026-09") & (df.is_closed == 0)]
    res = {r["segment"]: r for r in T.segment_breakdown("2026-09", "credit_band")["rows"]}
    for band, g in d.groupby("credit_band"):
        assert res[band]["n_loans"] == len(g)
        assert res[band]["delinquency_count_pct"] == _pct((g.dpd >= 30).sum(), len(g))
        assert res[band]["balance_share_pct"] == _pct(g.balance.sum(), d.balance.sum())


def test_vintage_matches_pandas(frames):
    df, _, _ = frames
    d = df[(df.mob == 3) & (df.is_closed == 0) & df.orig_month.between("2026-03", "2026-05") & (df.product_code == "P02")]
    res = {(r["orig_month"], r["channel"]): r for r in
           T.vintage_early_delinquency("2026-03", "2026-05", by=["channel"], product="P02")["rows"]}
    for (om, ch), g in d.groupby(["orig_month", "channel"]):
        r = res[(om, ch)]
        assert r["n_loans"] == len(g)
        if len(g) >= T.MIN_CELL:
            assert r["early_delinquency_pct"] == _pct((g.dpd >= 30).sum(), len(g))


def test_delinquency_flow_matches_pandas(frames):
    df, _, _ = frames
    d = df[df.month == "2026-09"]
    flow = T.delinquency_flow("2026-09")
    assert flow["new_delinquency"]["n"] == (d.event_type == "신규연체").sum()
    assert flow["sold_npl"]["n"] == (d.event_type == "매각").sum()
    assert flow["written_off"]["n"] == (d.event_type == "상각").sum()
    sold_ids = d.loc[d.event_type == "매각", "loan_id"]
    prev = df[(df.month == "2026-08") & df.loan_id.isin(sold_ids)]
    assert flow["sold_npl"]["balance_eok"] == round(prev.balance.sum() / 1e8, 2)


def test_early_warning_finds_planted_anomaly():
    """심어 둔 이상 징후(P02 × 대출비교플랫폼 × 601-700 × 2026-03~05)를 경보로 찾는다."""
    res = T.early_warning_scan("2026-01", "2026-08")
    hits = {(a["product"], a["channel"], a["credit_band"], a["orig_month"])
            for a in res["alerts"] if a["level"] == "경보"}
    for om in ("2026-03", "2026-04", "2026-05"):
        assert ("P02", "대출비교플랫폼", "601-700", om) in hits


def test_early_warning_false_alarms_are_few():
    res = T.early_warning_scan("2026-01", "2026-08")
    others = [a for a in res["alerts"] if a["level"] == "경보"
              and not (a["product"] == "P02" and a["channel"] == "대출비교플랫폼" and a["credit_band"] == "601-700")]
    assert len(others) <= 2


@pytest.mark.parametrize("bad", ["2026-13", "2026-1", "2026-01'; DROP TABLE loans;--", 202601, "2030-01"])
def test_rejects_bad_month(bad):
    with pytest.raises(T.ToolInputError):
        T.portfolio_trend(bad, "2026-09")


@pytest.mark.parametrize("kw", [dict(product="P99"), dict(channel="x' OR 1=1 --"), dict(credit_band="1000+")])
def test_rejects_bad_enum(kw):
    with pytest.raises(T.ToolInputError):
        T.portfolio_trend("2026-01", "2026-02", **kw)


def test_rejects_bad_dimension():
    with pytest.raises(T.ToolInputError):
        T.segment_breakdown("2026-09", "borrower_id")


def test_small_cells_are_masked():
    res = T.vintage_early_delinquency("2026-09", "2026-09", by=["product", "channel", "credit_band"], mob=1)
    small = [r for r in res["rows"] if r["n_loans"] < T.MIN_CELL]
    assert small, "작은 칸이 있어야 마스킹을 검사할 수 있다"
    assert all(r["early_delinquency_pct"] is None for r in small)


def test_db_is_read_only():
    con = T._connect()
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM loans")
    con.close()


def test_no_pii_columns_in_db():
    con = sqlite3.connect(T.DB_PATH)
    cols = {r[1] for t in ("borrowers", "loans", "loan_monthly") for r in con.execute(f"PRAGMA table_info({t})")}
    con.close()
    for pii in ("name", "rrn", "resident_no", "phone", "address", "account_no", "email"):
        assert pii not in cols
