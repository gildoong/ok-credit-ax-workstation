"""심사기준 what-if 시뮬레이션 검증."""
import sqlite3

import pandas as pd
import pytest

from src.ok_agent import tools as T
from src.ok_agent import whatif as W

SCOPE = {"product": "P02", "credit_band": "601-700"}


@pytest.fixture(scope="module")
def res():
    return W.simulate_tightening("2026-03", "2026-05", scope=SCOPE, action={"exclude_channel": "대출비교플랫폼"})


def test_counts_match_pandas(res):
    con = sqlite3.connect(T.DB_PATH)
    l = pd.read_sql("SELECT l.*, b.credit_band FROM loans l JOIN borrowers b USING(borrower_id)", con)
    con.close()
    seg = l[(l.product_code == "P02") & (l.credit_band == "601-700") & l.orig_month.between("2026-03", "2026-05")]
    assert res["baseline"]["n_loans"] == len(seg)
    kept = seg[seg.channel != "대출비교플랫폼"]
    assert res["scenario"]["n_loans"] == len(kept)
    assert res["baseline"]["orig_amount_eok"] == round(seg.amount.sum() / 1e8, 3)
    assert res["delta"]["n_loans_cut"] == len(kept) - len(seg)


def test_contribution_identity(res):
    b = res["baseline"]
    calc = (b["interest_income_eok"] - b["funding_cost_eok"] - b["variable_cost_eok"]
            - b["credit_loss_realized_eok"] - b["credit_loss_open_el_eok"])
    assert abs(calc - b["contribution_el_basis_eok"]) < 0.005


def test_el_basis_is_not_below_provision_for_delinquent_heavy_segment(res):
    assert res["baseline"]["credit_loss_open_el_eok"] >= res["baseline"]["credit_loss_open_provision_eok"]


def test_planted_anomaly_window_favours_tightening(res):
    assert res["delta"]["early_delinquency_mob3_pct_change"] < 0
    assert all(g["net_change_el_eok"] > 0 for g in res["sensitivity_net_change_el_eok"])


def test_short_window_has_truncation_warning_and_mature_reference(res):
    assert any("절단 편향" in w for w in res["warnings"])
    assert "delta" in res["mature_reference"]


def test_stress_recovery_increases_avoided_loss(res):
    g = {(x["funding_rate_pct"], x["sell_recovery_pct"]): x["net_change_el_eok"] for x in res["sensitivity_net_change_el_eok"]}
    assert g[(W.FUNDING_RATE_AVG, W.SELL_RECOVERY_STRESS)] >= g[(W.FUNDING_RATE_AVG, W.SELL_RECOVERY)]


def test_max_amount_caps_revolving_usage():
    r = W.simulate_tightening("2026-03", "2026-05", scope=SCOPE, action={"max_amount": 2_000_000})
    assert r["scenario"]["n_loans"] == r["baseline"]["n_loans"]          # 건수는 그대로
    assert r["scenario"]["orig_amount_eok"] <= r["baseline"]["orig_amount_eok"]
    assert any("사용률" in w for w in r["warnings"])


def test_min_credit_band_excludes_lower_bands():
    r = W.simulate_tightening("2026-01", "2026-03", scope={"product": "P01"}, action={"min_credit_band": "701-800"})
    con = sqlite3.connect(T.DB_PATH)
    n = con.execute("""SELECT COUNT(*) FROM loans l JOIN borrowers b USING(borrower_id)
                       WHERE l.product_code='P01' AND l.orig_month BETWEEN '2026-01' AND '2026-03'
                       AND b.credit_band IN ('701-800','801-900','900+')""").fetchone()[0]
    con.close()
    assert r["scenario"]["n_loans"] == n


@pytest.mark.parametrize("kw", [
    dict(action={}),
    dict(action={"raise_limit": True}),
    dict(action={"exclude_channel": "x' OR 1=1"}),
    dict(action={"max_amount": 10}),
    dict(scope={"product": "P99"}, action={"exclude_dsr_40_50": True}),
])
def test_rejects_bad_input(kw):
    args = dict(orig_from="2026-03", orig_to="2026-05", scope=SCOPE, action={"exclude_channel": "모바일앱"})
    args.update(kw)
    with pytest.raises(T.ToolInputError):
        W.simulate_tightening(**args)


def test_tiny_exclusion_is_masked():
    with pytest.raises(T.ToolInputError, match="너무 적어"):
        W.simulate_tightening("2026-05", "2026-05", scope={"product": "P04", "credit_band": "900+"},
                              action={"exclude_channel": "영업점·대출모집인"})
