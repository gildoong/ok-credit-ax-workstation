"""심사기준 조정 what-if 시뮬레이션 (설계: docs/02_whatif_simulation_design.md).

질문: 조기경보가 뜬 세그먼트에서 심사기준을 조였다면,
      피할 수 있었던 신용손실과 포기했어야 할 이자수익은 각각 얼마인가?

- 같은 취급월 범위에서 실제 취급된 대출(기준안)과, 시나리오 조건에 걸려 취급하지 않았을
  대출을 뺀 나머지(조정안)의 공헌이익을 비교한다.
- 기준을 '조이는' 방향만 지원한다. 거절된 신청자의 성과는 알 수 없기 때문이다(거절자 추론 문제).
- 공헌이익 = 이자수익(연체이자 포함) − 조달비용 − 변동비용(채널 중개수수료 + 관리 변동비) − 신용손실.
  고정비(인건비·전산비 등)는 대출을 줄여도 줄지 않으므로 빼지 않는다. 전사 판관비 기준(full-cost)은 참고로만 준다.
- 아직 매각·상각되지 않은 연체 채권의 손실은 두 기준으로 함께 준다:
  ① 감독규정 최소 충당금(하한)  ② 롤레이트 기대손실(과거 데이터에서 그 상태의 대출이 결국 매각·상각된 비율 × (1 − 회수율))
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from . import tools as T

# ---- 가정값 (출처: docs/02) ----------------------------------------------------
FUNDING_RATE_AVG = 3.17      # [공개] OK 2026 상반기 예수금 평균금리
FUNDING_RATE_MARGINAL = 4.30  # [공개] OK 비대면 1년 정기예금(2026-11말) = 신규 조달 한계금리
SELL_RECOVERY = 50.4         # [공개] 금융권 개인 연체채권 매각가율(2026 상반기)
SELL_RECOVERY_STRESS = 30.0  # [가정] 저축은행 무담보 채권은 더 낮을 수 있음
WRITEOFF_RECOVERY = 0.0      # [가정]
CHANNEL_FEE = {"대출비교플랫폼": 1.5, "모바일앱": 0.0, "영업점·대출모집인": 2.0}  # [가정] 취급액 대비 %
SERVICING_VAR = 0.5          # [가정] 잔액 대비 연 %, 채권관리 변동비
FULL_COST_OPEX = 1.72        # [공개 환산] 판관비 1~9월 1,398억 연환산 ÷ 총대출 10.8조 (참고용)
LATE_SPREAD = 3.0            # [공개] 연체이자 = 약정금리 + 3%p
LATE_CAP = 19.99             # [공개] 연체이자 최고
MIDRATE_CAP = 15.27          # [공개 보도] 2026 민간 중금리 신용대출 금리 상한(저축은행)
MIDRATE_BANDS = ("≤600", "601-700")  # [가정] 중·저신용 근사

LEVERS = ("min_credit_band", "exclude_channel", "exclude_multi_debt_3plus", "exclude_dsr_40_50", "max_amount")


# ---- 데이터 적재 -----------------------------------------------------------------
def _load(orig_from: str, orig_to: str, scope: dict) -> pd.DataFrame:
    where, params = T._filters(scope.get("product"), scope.get("channel"), scope.get("credit_band"))
    sql = f"""
        SELECT m.loan_id, m.month, m.mob, m.balance, m.dpd, m.status, m.provision_amount, m.event_type,
               m.is_closed, l.product_code, l.channel, l.orig_month, l.amount, l.rate, l.repayment_type,
               l.dsr_band, b.credit_band, b.multi_debt_cnt_band
        FROM loan_monthly m JOIN loans l USING(loan_id) JOIN borrowers b USING(borrower_id)
        WHERE l.orig_month BETWEEN ? AND ? {where}
        ORDER BY m.loan_id, m.mob"""
    with T._connect() as con:
        return pd.read_sql(sql, con, params=[orig_from, orig_to, *params])


@lru_cache(maxsize=1)
def roll_to_loss() -> dict[str, dict[str, float]]:
    """상태별로 그 이후 매각·상각으로 끝난 비율.

    2024년 월말 상태만 써서 이후 최소 23개월을 추적한다. 아직 상환 중인 대출도 분모에 넣는다
    (종결된 대출만 쓰면 치유 후 상환 중인 대출이 빠져 손실 전이율이 과대추정된다).
    """
    sql = """
        SELECT m.status, l.close_reason
        FROM loan_monthly m JOIN loans l USING(loan_id)
        WHERE m.month BETWEEN '2024-01' AND '2024-12' AND m.is_closed = 0"""
    with T._connect() as con:
        df = pd.read_sql(sql, con)
    g = df.assign(sold=df.close_reason.eq("매각"), wo=df.close_reason.eq("상각")).groupby("status")
    return {s: {"sold": round(float(x.sold.mean()), 4), "written_off": round(float(x.wo.mean()), 4)}
            for s, x in g}


def _loss_rate(status: str, sell_rec: float) -> float:
    r = roll_to_loss().get(status, {"sold": 0.0, "written_off": 0.0})
    return r["sold"] * (1 - sell_rec / 100) + r["written_off"] * (1 - WRITEOFF_RECOVERY / 100)


# ---- 대출 단위 손익 ----------------------------------------------------------------
def _per_loan(df: pd.DataFrame, funding: float, sell_rec: float, cap: float | None) -> pd.DataFrame:
    """대출 1건당 실현 손익. cap이 있으면 잔액을 cap 기준으로 줄인다(한도 축소 시나리오)."""
    d = df.copy()
    d["prev_bal"] = d.groupby("loan_id").balance.shift(1).fillna(0)
    if cap:
        # 원리금균등: 원금이 상한으로 줄었다고 보고 잔액·충당금을 비례 축소한다.
        # 한도대출: 사용액 중 새 한도를 넘는 부분만 사라진다(사용률 상한 100%). 충당금은 줄어든 잔액 비율만큼 줄인다.
        rev = (d.repayment_type == "한도대출").to_numpy()
        scale = np.where(d.amount > cap, cap / d.amount, 1.0)
        old_bal = d.balance.to_numpy(dtype=float)
        new_bal = np.where(rev, np.minimum(old_bal, cap), old_bal * scale)
        prov_scale = np.where(old_bal > 0, new_bal / np.maximum(old_bal, 1), scale)
        d["balance"] = new_bal
        d["prev_bal"] = np.where(rev, np.minimum(d.prev_bal, cap), d.prev_bal * scale)
        d["provision_amount"] = d.provision_amount * prov_scale
    r = d.rate / 100 / 12
    late_r = np.minimum(d.rate + LATE_SPREAD, LATE_CAP) / 100 / 12
    # 연체 구간이 해소로 끝나면 그 구간의 이자(연체이자 포함)는 해소 시점에 받은 것으로 본다
    d["delinq"] = d.dpd >= 30
    d["seg"] = (d.delinq != d.groupby("loan_id").delinq.shift(1)).cumsum()
    seg_end = d.groupby("seg").tail(1)[["seg", "loan_id", "mob"]]
    nxt = d[["loan_id", "mob", "event_type"]].copy()
    nxt["mob"] = nxt.mob - 1
    seg_end = seg_end.merge(nxt, on=["loan_id", "mob"], how="left")
    cured_segs = set(seg_end.loc[seg_end.event_type == "연체해소", "seg"])
    paid_delinq = d.delinq & d.seg.isin(cured_segs)

    open_row = (d.is_closed == 0) & (d.mob >= 1)
    interest = np.where(open_row & ~d.delinq, d.prev_bal * r, 0.0)
    interest += np.where(open_row & paid_delinq, d.prev_bal * late_r, 0.0)
    # 완제·중도상환 달: 마지막 한 달치 이자를 직전 잔액으로 받는다
    final = d.event_type.isin(["중도상환", "정상완제"])
    interest += np.where(final, d.prev_bal * r, 0.0)
    d["interest"] = interest
    bal_for_cost = np.where(d.is_closed == 1, d.prev_bal, d.balance)
    d["funding"] = np.where(d.mob >= 1, bal_for_cost * funding / 100 / 12, 0.0)
    d["servicing"] = np.where(d.mob >= 1, bal_for_cost * SERVICING_VAR / 100 / 12, 0.0)
    d["fullcost"] = np.where(d.mob >= 1, bal_for_cost * FULL_COST_OPEX / 100 / 12, 0.0)
    d["loss_sold"] = np.where(d.event_type == "매각", d.prev_bal * (1 - sell_rec / 100), 0.0)
    d["loss_wo"] = np.where(d.event_type == "상각", d.prev_bal * (1 - WRITEOFF_RECOVERY / 100), 0.0)

    g = d.groupby("loan_id")
    last = g.tail(1).set_index("loan_id")
    out = pd.DataFrame({
        "interest": g.interest.sum(), "funding": g.funding.sum(), "servicing": g.servicing.sum(),
        "fullcost": g.fullcost.sum(), "loss_realized": g.loss_sold.sum() + g.loss_wo.sum(),
        "months": g.mob.max(),
    })
    open_last = last.is_closed == 0
    out["loss_open_prov"] = np.where(open_last, last.provision_amount, 0.0)
    lr = last.status.map(lambda s: _loss_rate(s, sell_rec))
    out["loss_open_el"] = np.where(open_last & (last.status != "정상"), last.balance * lr, 0.0)
    # 정상 잔액의 기대손실은 기준안·조정안 공통으로 충당금(1%)을 쓴다
    out["loss_open_el"] += np.where(open_last & (last.status == "정상"), last.provision_amount, 0.0)
    first = g.head(1).set_index("loan_id")
    amt = first.amount.astype(float)
    if cap:
        amt = np.minimum(amt, cap)
    out["amount"] = amt
    out["channel_fee"] = amt * first.channel.map(CHANNEL_FEE).fillna(0) / 100
    m3 = d[(d.mob == 3) & (d.is_closed == 0)].set_index("loan_id").reindex(out.index)   # tools.py 빈티지와 같은 분모
    out["mob3_delinq"] = m3.dpd.ge(30).fillna(False)
    out["has_mob3"] = m3.dpd.notna()
    out["midrate"] = (first.rate <= MIDRATE_CAP) & first.credit_band.isin(MIDRATE_BANDS)
    for col in ("product_code", "channel", "credit_band", "multi_debt_cnt_band", "dsr_band", "rate"):
        out[col] = first[col]
    return out


def _summ(p: pd.DataFrame) -> dict:
    def eok(x): return round(float(x) / 1e8, 3)
    var_cost = p.funding + p.servicing + p.channel_fee
    c_prov = p.interest - var_cost - p.loss_realized - p.loss_open_prov
    c_el = p.interest - var_cost - p.loss_realized - p.loss_open_el
    n3 = int(p.has_mob3.sum())
    return dict(
        n_loans=int(len(p)), orig_amount_eok=eok(p.amount.sum()),
        midrate_orig_eok=eok(p.loc[p.midrate, "amount"].sum()),
        interest_income_eok=eok(p.interest.sum()), funding_cost_eok=eok(p.funding.sum()),
        variable_cost_eok=eok(p.servicing.sum() + p.channel_fee.sum()),
        credit_loss_realized_eok=eok(p.loss_realized.sum()),
        credit_loss_open_provision_eok=eok(p.loss_open_prov.sum()),
        credit_loss_open_el_eok=eok(p.loss_open_el.sum()),
        contribution_provision_basis_eok=eok(c_prov.sum()), contribution_el_basis_eok=eok(c_el.sum()),
        contribution_fullcost_el_basis_eok=eok((c_el - p.fullcost + p.servicing).sum()),
        early_delinquency_mob3_pct=T._pct(int(p.mob3_delinq.sum()), n3) if n3 >= T.MIN_CELL else None,
        avg_rate_pct=round(float(p.rate.mean()), 2) if len(p) else None,
    )


def _excluded_mask(p: pd.DataFrame, action: dict) -> pd.Series:
    m = pd.Series(False, index=p.index)
    if action.get("min_credit_band"):
        order = list(T.CREDIT_BANDS)
        floor = order.index(action["min_credit_band"])
        m |= p.credit_band.map(order.index) < floor
    if action.get("exclude_channel"):
        m |= p.channel == action["exclude_channel"]
    if action.get("exclude_multi_debt_3plus"):
        m |= p.multi_debt_cnt_band == "3개+"
    if action.get("exclude_dsr_40_50"):
        m |= p.dsr_band == "40~50%"
    return m


def _validate(orig_from, orig_to, scope, action):
    f, t = T._month(orig_from, "orig_from"), T._month(orig_to, "orig_to")
    if f > t:
        raise T.ToolInputError("orig_from이 orig_to보다 늦습니다.")
    scope = {k: v for k, v in (scope or {}).items() if v not in (None, "", "null", "None")}
    T._filters(scope.get("product"), scope.get("channel"), scope.get("credit_band"))  # 값 검사
    action = {k: v for k, v in (action or {}).items() if v not in (None, False, "", "null")}
    unknown = set(action) - set(LEVERS)
    if unknown:
        raise T.ToolInputError(f"지원하지 않는 시나리오 레버: {sorted(unknown)}. 가능: {LEVERS}")
    if not action:
        raise T.ToolInputError("시나리오 레버를 하나 이상 지정하세요.")
    if "min_credit_band" in action:
        T._enum(action["min_credit_band"], T.CREDIT_BANDS, "min_credit_band")
    if "exclude_channel" in action:
        T._enum(action["exclude_channel"], T.CHANNELS, "exclude_channel")
    if "max_amount" in action:
        v = action["max_amount"]
        if not isinstance(v, (int, float)) or not 100_000 <= v <= 100_000_000:
            raise T.ToolInputError("max_amount는 10만~1억원 사이 숫자(원)여야 합니다.")
    return f, t, scope, action


def simulate_tightening(orig_from: str, orig_to: str, scope: dict | None = None, action: dict | None = None,
                        funding_rate_pct: float = FUNDING_RATE_AVG,
                        sell_recovery_pct: float = SELL_RECOVERY) -> dict[str, Any]:
    """심사기준을 조였을 때의 공헌이익 변화(기준안 vs 조정안) + 민감도 + 경고."""
    f, t, scope, action = _validate(orig_from, orig_to, scope, action)
    raw = _load(f, t, scope)
    if raw.empty:
        raise T.ToolInputError("조건에 맞는 대출이 없습니다.")
    if raw.loan_id.nunique() < T.MIN_CELL:
        raise T.ToolInputError(f"대상 대출이 {raw.loan_id.nunique()}건으로 너무 적어 공개하지 않습니다(내규 제6조).")
    lo, hi = T.data_range()

    def run(funding, sell):
        base = _per_loan(raw, funding, sell, None)
        excl = _excluded_mask(base, action)
        kept_raw = raw[~raw.loan_id.isin(base.index[excl])]
        scen = _per_loan(kept_raw, funding, sell, action.get("max_amount")) if len(kept_raw) else base.iloc[0:0]
        return base, scen, excl

    base, scen, excl = run(funding_rate_pct, sell_recovery_pct)
    if 0 < excl.sum() < T.MIN_CELL:
        raise T.ToolInputError(f"시나리오로 빠지는 대출이 {int(excl.sum())}건으로 너무 적어 공개하지 않습니다(내규 제6조).")
    if action.get("max_amount"):
        capped = int(((base.amount > action["max_amount"]) & ~excl).sum())
        if 0 < capped < T.MIN_CELL:
            raise T.ToolInputError(f"한도 상한에 걸리는 대출이 {capped}건으로 너무 적어 공개하지 않습니다(내규 제6조).")
        if capped == 0 and excl.sum() == 0:
            raise T.ToolInputError("한도 상한에 걸리는 대출이 없습니다. 더 낮은 상한을 지정하세요.")
    b, s = _summ(base), _summ(scen)
    delta = {
        "n_loans_cut": s["n_loans"] - b["n_loans"],
        "orig_amount_cut_eok": round(s["orig_amount_eok"] - b["orig_amount_eok"], 3),
        "midrate_orig_cut_eok": round(s["midrate_orig_eok"] - b["midrate_orig_eok"], 3),
        "forgone_interest_eok": round(s["interest_income_eok"] - b["interest_income_eok"], 3),
        "saved_funding_and_variable_cost_eok": round(
            (b["funding_cost_eok"] + b["variable_cost_eok"]) - (s["funding_cost_eok"] + s["variable_cost_eok"]), 3),
        "avoided_loss_provision_basis_eok": round(
            (b["credit_loss_realized_eok"] + b["credit_loss_open_provision_eok"])
            - (s["credit_loss_realized_eok"] + s["credit_loss_open_provision_eok"]), 3),
        "avoided_loss_el_basis_eok": round(
            (b["credit_loss_realized_eok"] + b["credit_loss_open_el_eok"])
            - (s["credit_loss_realized_eok"] + s["credit_loss_open_el_eok"]), 3),
        "net_contribution_change_provision_eok": round(
            s["contribution_provision_basis_eok"] - b["contribution_provision_basis_eok"], 3),
        "net_contribution_change_el_eok": round(s["contribution_el_basis_eok"] - b["contribution_el_basis_eok"], 3),
        "early_delinquency_mob3_pct_change": None if (b["early_delinquency_mob3_pct"] is None
                                                      or s["early_delinquency_mob3_pct"] is None)
        else round(s["early_delinquency_mob3_pct"] - b["early_delinquency_mob3_pct"], 2),
    }
    grid = []
    for fr in (FUNDING_RATE_AVG, FUNDING_RATE_MARGINAL):
        for sr in (SELL_RECOVERY, SELL_RECOVERY_STRESS):
            gb, gs, _ = run(fr, sr)
            grid.append(dict(funding_rate_pct=fr, sell_recovery_pct=sr,
                             net_change_el_eok=round(_summ(gs)["contribution_el_basis_eok"]
                                                     - _summ(gb)["contribution_el_basis_eok"], 3)))
    avg_obs = round(float(base.months.mean()), 1)
    open_share = (b["credit_loss_open_el_eok"] /
                  max(b["credit_loss_realized_eok"] + b["credit_loss_open_el_eok"], 1e-9))
    warnings = [
        "합성 데이터 기반 참고치이며 실제 OK저축은행 실적이 아닙니다. 실제 심사기준 변경은 내규 제5조에 따라 담당 부서 결재로 결정합니다.",
        "거절자 추론 한계로 기준을 조이는 방향만 계산합니다. 기준 강화에 따른 고객 이탈·타 상품 전환·역선택 효과는 반영하지 않았습니다.",
        "공헌이익은 변동비만 뺀 값이며 자본비용(RAROC)은 반영하지 않았습니다.",
    ]
    if avg_obs < 12:
        warnings.append(f"평균 관측 기간이 {avg_obs}개월로 짧아 이자수익과 확정 손실이 모두 과소평가됩니다(절단 편향). "
                        "같은 세그먼트의 성숙 코호트 결과(mature_reference)와 함께 보세요.")
    if open_share > 0.5:
        warnings.append(f"신용손실의 {round(100 * open_share)}%가 아직 매각·상각되지 않은 채권의 추정치입니다. "
                        "충당금 기준(하한)과 롤레이트 기대손실 기준의 차이를 함께 확인하세요.")
    if action.get("max_amount") and scope.get("product") in (None, "P02"):
        warnings.append("한도대출(P02)은 한도를 줄여도 사용률이 올라갈 수 있어, 연체 여부 불변 가정은 손실 절감을 낙관적으로 봅니다.")
    signs = {(g["net_change_el_eok"] > 0) - (g["net_change_el_eok"] < 0) for g in grid}
    verdict = ("네 가지 가정 조합 모두에서 공헌이익이 늘어납니다(기준 강화가 유리)." if signs == {1}
               else "네 가지 가정 조합 모두에서 공헌이익이 줄어듭니다(포기 이자가 피한 손실보다 큼)." if signs == {-1}
               else "네 가지 가정 조합 모두에서 공헌이익 변화가 거의 없습니다." if signs == {0}
               else "가정에 따라 공헌이익 증감의 방향이 바뀝니다. 조달금리·회수율 가정을 먼저 확정해야 합니다.")
    direction = {1: "up", -1: "down", 0: "flat"}.get(next(iter(signs)), "mixed") if len(signs) == 1 else "mixed"
    result = dict(
        scope=dict(orig_from=f, orig_to=t, as_of=hi, avg_observed_months=avg_obs, filters=scope, action=action),
        assumptions=dict(funding_rate_pct=funding_rate_pct, sell_recovery_pct=sell_recovery_pct,
                         writeoff_recovery_pct=WRITEOFF_RECOVERY, channel_fee_pct=CHANNEL_FEE,
                         servicing_variable_pct=SERVICING_VAR, full_cost_opex_pct_reference=FULL_COST_OPEX,
                         late_interest="약정금리+3%p, 최고 19.99%", midrate_cap_pct=MIDRATE_CAP,
                         roll_to_loss_by_status=roll_to_loss()),
        baseline=b, scenario=s, delta=delta,
        sensitivity_net_change_el_eok=grid, verdict=verdict, direction=direction, warnings=warnings,
        per_100m_orig=dict(  # 기간 길이가 다른 창끼리 비교할 수 있게 취급액 1억원당으로도 준다
            net_change_el_eok=round(-1 * (s["contribution_el_basis_eok"] - b["contribution_el_basis_eok"])
                                    / min(-1e-9, s["orig_amount_eok"] - b["orig_amount_eok"]), 4)
            if s["orig_amount_eok"] != b["orig_amount_eok"] else None),
        definition=("공헌이익=이자수익(연체 해소 시 연체이자 포함)−조달비용−변동비(채널 중개수수료+채권관리 변동비)−신용손실. "
                    "신용손실=매각·상각 실현손실+미종결 채권 추정손실(충당금 기준/롤레이트 기대손실 기준)."),
    )
    # 성숙 코호트 참고치: 같은 세그먼트·같은 레버를 12개월 이상 관측된 취급분에 적용
    if avg_obs < 12:
        mt = T._shift(hi, -12)
        mf = max(lo, T._shift(mt, -11))
        if mf <= mt and (mf, mt) != (f, t):
            try:
                ref = simulate_tightening(mf, mt, scope, action, funding_rate_pct, sell_recovery_pct)
                result["mature_reference"] = dict(orig_from=mf, orig_to=mt,
                                                  avg_observed_months=ref["scope"]["avg_observed_months"],
                                                  delta=ref["delta"], verdict=ref["verdict"],
                                                  per_100m_orig=ref["per_100m_orig"])
            except T.ToolInputError as e:
                result["mature_reference"] = dict(note=str(e))
    return result
