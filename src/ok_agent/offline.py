"""API 키가 없을 때 쓰는 규칙 기반 오프라인 모드.

LLM 없이 질문 유형을 키워드로 나누고, 같은 검증된 함수와 규정 검색을 호출해
정해진 양식으로 답을 조립한다. 데모·회귀 테스트용이며 LLM 에이전트를 대신하지 않는다.
"""
from __future__ import annotations

import re

from . import tools as T
from .search import search_regulations
from .whatif import simulate_tightening

_MONTH_RE = re.compile(r"(20\d\d)\s*[년\-./]\s*(\d{1,2})\s*월?")


def _months(q: str) -> list[str]:
    return [f"{y}-{int(m):02d}" for y, m in _MONTH_RE.findall(q) if 1 <= int(m) <= 12]


def _call(calls, name, fn, **kw):
    calls.append(dict(name=name, input=kw, error=False))
    return fn(**kw)


def _cite(hits):
    return "\n".join(f"- {h['source']} ({h['heading']})" for h in hits)


def answer_offline(q: str) -> tuple[str, list[dict]]:
    calls: list[dict] = []
    try:
        return _answer(q, calls)
    except T.ToolInputError as e:
        return f"조회 조건이 맞지 않아 답할 수 없습니다: {e}", calls


def _seg_filters(q: str) -> dict:
    """질문에 적힌 상품·채널·신용점수 구간을 뽑는다."""
    out = {}
    names = {r["product_code"]: r for r in T.product_catalog()["rows"]}
    for code, r in names.items():
        if code in q or r["display_name"].replace(" ", "") in q.replace(" ", ""):
            out["product"] = code
    for ch in T.CHANNELS:
        if ch in q or ch.split("·")[0] in q:
            out["channel"] = ch
    for b in T.CREDIT_BANDS:
        if b in q or (b == "≤600" and re.search(r"600\s*(점)?\s*이하", q)):
            out["credit_band"] = b
    return out


def _answer(q: str, calls: list[dict]) -> tuple[str, list[dict]]:
    lo, hi = T.data_range()
    months = _months(q)
    for m in months:
        if not (lo <= m <= hi):
            return (f"요청한 {m}은 데이터 기간({lo}~{hi}) 밖이라 답할 수 없습니다. "
                    "기간 안의 월로 다시 질문해 주세요.", calls)
    month = months[-1] if months else hi
    prev = T._shift(month, -1)
    yoy = T._shift(month, -12)

    if re.search(r"기준을?\s*(조였|조이면|조인다면|강화하면|강화했다면|올리면|올렸다면|완화|낮추)|차단하면|차단했다면|막았|막으면"
                 r"|제한하면|제한했다면|시뮬레이션|what-?if|이상만|승인했다면|승인하면|줄였다면|줄이면", q, re.I):
        if re.search(r"완화|낮추|늘리|확대|풀면|풀었", q):
            return ("기준을 완화하는 경우는 계산하지 않습니다. 지금까지 거절된 신청자는 대출 성과 데이터가 없어 "
                    "승인했을 때의 연체를 알 수 없기 때문입니다(거절자 추론 문제). 기준을 조이는 시나리오만 지원합니다."), calls
        return _whatif(q, months, calls), calls
    if re.search(r"보고서|리포트|월간", q):
        return _report(month, calls), calls
    if re.search(r"경보|이상\s*징후|급증|조기|튀", q):
        return _warning(month if months else None, calls, _seg_filters(q)), calls
    if re.search(r"왜|원인|이유|떨어|하락|상승|올랐|내렸|분해", q) and re.search(r"연체", q):
        return _explain(month, prev, calls), calls
    seg_by = next((d for kw, d in [("신용점수", "credit_band"), ("상품별", "product"), ("채널", "channel"),
                                    ("다중채무", "multi_debt_cnt_band"), ("DSR", "dsr_band"), ("직업", "job_type"),
                                    ("연령", "age_band")] if kw in q), None)
    if seg_by and re.search(r"구간|별", q) and re.search(r"연체", q):
        rows = _call(calls, "segment_breakdown", T.segment_breakdown, month=month, by=seg_by)["rows"]
        rows = [r for r in rows if r["delinquency_balance_pct"] is not None]
        worst = max(rows, key=lambda r: r["delinquency_balance_pct"])
        table = "\n".join(f"- {r['segment']}: 연체율(잔액) {r['delinquency_balance_pct']}%, 잔액 비중 "
                          f"{r['balance_share_pct']}%, {r['n_loans']:,}건" for r in rows)
        return (f"{month} 월말 기준 {seg_by}별 연체율입니다(segment_breakdown).\n\n{table}\n\n"
                f"가장 높은 구간은 {worst['segment']}({worst['delinquency_balance_pct']}%)입니다."), calls
    if re.search(r"한도|상품\s*(조건|기준|목록)|금리\s*범위|대상", q):
        rows = _call(calls, "product_catalog", T.product_catalog)["rows"]
        hit = [r for r in rows if r["display_name"].replace(" ", "") in q.replace(" ", "")] or rows
        def won(x): return f"{x / 10_000:,.0f}만원"
        table = "\n".join(f"- {r['product_code']} {r['display_name']}: 금리 {r['rate_min']}~{r['rate_max']}%, "
                          f"한도 {won(r['amount_min'])}~{won(r['amount_max'])}, 기간 {r['terms']}개월, "
                          f"대상 {r['eligibility']}, {r['repayment_type']}" for r in hit)
        return f"상품 기준입니다(product_catalog).\n\n{table}", calls
    if months and re.search(r"연체율|고정이하|잔액", q) and not re.search(r"분류|며칠|적립", q):
        lo_m = yoy if yoy >= lo else lo
        rows = _call(calls, "portfolio_trend", T.portfolio_trend, start_month=lo_m, end_month=month)["rows"]
        cur, py = rows[-1], rows[0]
        cmp = (f"전년동월({py['month']}) 잔액 기준 연체율은 {py['delinquency_balance_pct']}%였습니다. "
               if py["month"] == yoy else "전년동월은 데이터 기간 밖이라 비교하지 않았습니다. ")
        return (f"{month} 월말 개인신용대출 연체율(30일+)은 잔액 기준 {cur['delinquency_balance_pct']}%, "
                f"건수 기준 {cur['delinquency_count_pct']}%, 고정이하여신비율은 {cur['npl_ratio_pct']}%입니다. "
                f"{cmp}(근거: portfolio_trend)"), calls
    if re.search(r"기준|규정|분류|충당금|요주의|고정이하|회수의문|연체이자|금리|DSR|조항|내규", q):
        hits = _call(calls, "search_regulations", search_regulations, query=q, k=3)["hits"]
        if not hits:
            return "관련 조항을 찾지 못했습니다. 질문을 바꿔 다시 시도해 주세요.", calls
        body = "\n\n".join(f"[{h['source']}] {h['heading']}\n{h['text'][:600]}" for h in hits)
        return f"관련 조항입니다(오프라인 모드는 조항 원문을 그대로 보여 줍니다).\n\n{body}", calls
    if re.search(r"연체율|고정이하|잔액", q):
        lo_m = yoy if yoy >= lo else lo
        rows = _call(calls, "portfolio_trend", T.portfolio_trend, start_month=lo_m, end_month=month)["rows"]
        cur, py = rows[-1], rows[0]
        return (f"{month} 월말 개인신용대출 연체율(30일+)은 잔액 기준 {cur['delinquency_balance_pct']}%, "
                f"건수 기준 {cur['delinquency_count_pct']}%, 고정이하여신비율은 {cur['npl_ratio_pct']}%입니다. "
                f"{py['month']}의 잔액 기준 연체율 {py['delinquency_balance_pct']}%와 비교한 값입니다. "
                f"(근거: portfolio_trend)"), calls
    return ("오프라인 모드는 연체율 조회, 연체율 변동 원인, 조기경보, 월간 보고서, 규정 조회만 지원합니다. "
            "API 키를 설정하면 Claude 에이전트가 자유 질문에 답합니다."), calls


def _explain(month, prev, calls) -> str:
    lo, _ = T.data_range()
    if month <= lo:
        return f"{month}은 데이터 첫 달이라 직전 월과 비교할 수 없습니다. 이후 월로 다시 질문해 주세요."
    tr = _call(calls, "portfolio_trend", T.portfolio_trend, start_month=prev, end_month=month)["rows"]
    f_now = _call(calls, "delinquency_flow", T.delinquency_flow, month=month)
    f_prev = _call(calls, "delinquency_flow", T.delinquency_flow, month=prev)
    reg = _call(calls, "search_regulations", search_regulations, query="연체율 하락 해석 매각 상각 믹스", k=2)["hits"]
    a, b = tr[0], tr[-1]
    diff = round(b["delinquency_balance_pct"] - a["delinquency_balance_pct"], 2)
    qe = int(month[-2:]) in (3, 6, 9, 12)
    lines = [
        f"결론: {month} 잔액 기준 연체율은 {b['delinquency_balance_pct']}%로 전월({a['delinquency_balance_pct']}%) 대비 {diff:+}%p 변했습니다.",
        "",
        "원인 분해 (delinquency_flow):",
        f"- 신규연체 유입: {f_now['new_delinquency']['n']}건, {f_now['new_delinquency']['balance_eok']}억원 (전월 {f_prev['new_delinquency']['n']}건)",
        f"- NPL 매각: {f_now['sold_npl']['n']}건, {f_now['sold_npl']['balance_eok']}억원 / 상각: {f_now['written_off']['n']}건, {f_now['written_off']['balance_eok']}억원",
        f"- 고신용(701점+) 잔액 비중: {f_now['high_credit_balance_share_pct']}% (전월 {f_prev['high_credit_balance_share_pct']}%)",
        "",
    ]
    more_new = f_now["new_delinquency"]["n"] > f_prev["new_delinquency"]["n"]
    if diff < 0 and qe and f_now["sold_npl"]["n"] > 2 * max(f_prev["sold_npl"]["n"], 1):
        lines.append("해석: 분기말 매각·상각으로 연체 잔액이 빠진 효과가 큽니다. 신규연체 유입이 줄었다고 단정하기 어렵습니다.")
    elif diff < 0 and not more_new:
        lines.append("해석: 신규연체 유입 감소가 하락의 주요 원인으로 보입니다.")
    elif diff < 0:
        lines.append("해석: 신규연체 유입은 늘었는데 연체율이 내렸습니다. 연체 해소·상각이나 잔액 증가(분모 효과)를 함께 확인해야 합니다.")
    elif f_prev["sold_npl"]["n"] > 2 * max(f_now["sold_npl"]["n"], 1):
        lines.append("해석: 직전 분기말 매각으로 낮아졌던 연체율이 매각 없는 달에 다시 쌓인 영향이 큽니다. 전년동월·직전 분기말과 비교해 판단하세요.")
    elif more_new:
        lines.append("해석: 신규연체 유입 증가가 상승의 주요 원인으로 보입니다.")
    else:
        lines.append("해석: 신규연체 유입은 늘지 않았습니다. 연체 장기화(해소 감소)나 잔액 감소(분모 효과)를 확인해야 합니다.")
    lines += ["", "규정 근거:", _cite(reg)]
    return "\n".join(lines)


def _warning(month, calls, seg=None, anchor=None) -> str:
    lo, hi = T.data_range()
    last_obs = T._shift(hi, -3)  # MOB 3 관측이 가능한 마지막 취급월
    if month:   # 질문에 월이 있으면 그 취급월 전후를 본다
        if month > last_obs:
            return f"{month} 취급분은 아직 취급 후 3개월이 지나지 않아 초기연체율을 판단할 수 없습니다(관측 가능: {last_obs}까지)."
        frm, to = max(lo, T._shift(month, -2)), min(last_obs, T._shift(month, 2))
    else:
        to = min(last_obs, T._shift(anchor, -3)) if anchor else last_obs
        if to < lo:
            return "취급 후 3개월이 지난 코호트가 데이터 기간 안에 없어 조기경보를 판정할 수 없습니다."
        frm = max(lo, T._shift(to, -7))
    res = _call(calls, "early_warning_scan", T.early_warning_scan, orig_from=frm, orig_to=to)
    reg = _call(calls, "search_regulations", search_regulations, query="조기경보 기준 표본 연속", k=1)["hits"]
    al = [a for a in res["alerts"] if a["level"] in ("경보", "주의")]
    seg = seg or {}
    if seg:
        al = [a for a in al if all(a[k] == v for k, v in seg.items())]
    if month and seg and len(seg) == 3:
        hit = [a for a in al if a["orig_month"] == month]
        rows = _call(calls, "vintage_early_delinquency", T.vintage_early_delinquency,
                     orig_from=frm, orig_to=to, **seg)["rows"]
        trend = ", ".join(f"{r['orig_month']} {r['early_delinquency_pct']}%({r['n_loans']}건)" for r in rows)
        if hit:
            a = hit[0]
            verdict = (f"{month} 취급분은 [{a['level']}]입니다. 초기연체율 {a['early_delinquency_pct']}% "
                       f"(직전 6개월 {a['prior_6m_pct']}%, p={a['p_value']}), 연속 {a['consecutive_months']}개월째입니다.")
            if a["consecutive_months"] < 2:
                around = [x for x in al if x["orig_month"] != month]
                verdict += (" 단발(연속 1개월) 경보이고 전후 취급월에는 기준을 넘지 않았습니다. 내규 제3조 4항에 따라 "
                            "한 달짜리 급등만으로 심사기준을 바꾸기보다 다음 코호트까지 관찰을 권합니다."
                            if not around else " 전후 취급월에도 경보가 있어 연속 여부를 함께 검토해야 합니다.")
        else:
            verdict = f"{month} 취급분은 경보·주의 기준을 넘지 않았습니다."
        return (f"{'×'.join(seg.values())} 세그먼트 점검 (early_warning_scan, vintage_early_delinquency)\n\n"
                f"{verdict}\n\n취급월별 초기연체율(MOB 3): {trend}\n\n규정 근거:\n{_cite(reg)}")
    if not al:
        body = f"{frm}~{to} 취급분에서 경보·주의 기준을 넘은 세그먼트가 없습니다."
    else:
        body = "\n".join(
            f"- [{a['level']}] {a['product']} × {a['channel']} × {a['credit_band']} / 취급 {a['orig_month']}: "
            f"초기연체율 {a['early_delinquency_pct']}% (표본 {a['n_loans']}건, 직전 6개월 {a['prior_6m_pct']}%, "
            f"전체 {a['portfolio_pct']}%, 연속 {a['consecutive_months']}개월, p={a['p_value']})" for a in al)
    obs = sum(1 for a in res["alerts"] if a["level"] == "관찰")
    return (f"조기경보 점검 ({frm}~{to} 취급분, MOB 3 기준, early_warning_scan)\n\n{body}\n\n"
            f"표본 부족으로 '관찰'만 된 세그먼트: {obs}개\n\n규정 근거:\n{_cite(reg)}\n\n"
            "연속 2개월 이상 경보가 난 세그먼트를 우선 검토하고, 심사기준 변경은 담당 부서 결재로 결정합니다.")


def _report(month, calls) -> str:
    lo, _ = T.data_range()
    yoy = max(lo, T._shift(month, -12))
    tr = _call(calls, "portfolio_trend", T.portfolio_trend, start_month=yoy, end_month=month)["rows"]
    cur, py = tr[-1], tr[0]
    prv = tr[-2] if len(tr) > 1 else cur
    return "\n".join([
        f"# {month} 개인신용대출 모니터링 보고서 (오프라인 모드 초안)",
        "",
        "## 1. 요약",
        f"- 연체율(잔액, 30일+): {cur['delinquency_balance_pct']}% ("
        + (f"전월 {prv['delinquency_balance_pct']}%, " if prv is not cur else "전월 데이터 없음, ")
        + (f"전년동월 {py['delinquency_balance_pct']}%)" if py["month"] == T._shift(month, -12)
           else f"전년동월은 데이터 밖, 데이터 첫 달 {py['month']} {py['delinquency_balance_pct']}%)"),
        f"- 고정이하여신비율: {cur['npl_ratio_pct']}%" + (f" (전월 {prv['npl_ratio_pct']}%)" if prv is not cur else ""),
        f"- 잔액: {cur['balance_eok']}억원, 잔존 {cur['n_loans']:,}건",
        "",
        "## 2. 변동 원인 분해",
        _explain(month, T._shift(month, -1), calls).split("\n\n", 1)[-1],
        "",
        "## 3. 조기경보 세그먼트",
        _warning(None, calls, anchor=month),
        "",
        "## 4. 데이터 한계",
        "- 합성 데이터이며 개인신용대출만 포함합니다(기업·담보대출 제외). 공시 연체율과 직접 비교하지 않습니다.",
        "- 건전성 분류는 연체일수만으로 근사했습니다(01_자산건전성분류_대손충당금 제3조).",
    ])


_BAND_LOWER = {"≤600": 0, "601-700": 601, "701-800": 701, "801-900": 801, "900+": 901}


def _whatif(q: str, months: list[str], calls) -> str:
    seg = _seg_filters(q)
    action: dict = {}
    ch = seg.pop("channel", None)
    if ch and re.search(r"차단|막|제한|빼|중단", q):
        action["exclude_channel"] = ch
    elif ch:
        seg["channel"] = ch
    if "다중채무" in q:
        action["exclude_multi_debt_3plus"] = True
    if re.search(r"DSR", q, re.I):
        action["exclude_dsr_40_50"] = True
    m = re.search(r"(\d{3})\s*점\s*이상", q)
    if m:
        n = int(m.group(1))
        action["min_credit_band"] = next(b for b, lo in _BAND_LOWER.items() if lo >= n - 1 or b == "900+")
    m = re.search(r"한도[^\d]*(\d+)\s*만\s*원", q)
    if m:
        action["max_amount"] = int(m.group(1)) * 10_000
    lo, hi = T.data_range()
    if months:
        f, t = min(months), max(months)
    else:   # 월이 없으면 가장 최근 경보 세그먼트·취급월에 적용
        last_obs = T._shift(hi, -3)
        al = [a for a in _call(calls, "early_warning_scan", T.early_warning_scan,
                               orig_from=max(lo, T._shift(last_obs, -7)), orig_to=last_obs)["alerts"]
              if a["level"] == "경보"]
        if seg:
            al = [a for a in al if all(a.get(k) == v for k, v in seg.items())]
        if not al:
            return "최근 경보 세그먼트가 없어 시뮬레이션 대상을 정하지 못했습니다. 취급월과 세그먼트를 지정해 주세요."
        top = al[0]
        key = (top["product"], top["channel"], top["credit_band"])
        ms = sorted(a["orig_month"] for a in al if (a["product"], a["channel"], a["credit_band"]) == key)
        f, t = ms[0], ms[-1]
        if not seg:
            seg = {"product": top["product"], "credit_band": top["credit_band"]}
            if not action:
                action["exclude_channel"] = top["channel"]
    if not action:
        return ("어떤 기준을 조일지 알려 주세요. 예: '대출비교플랫폼을 막았다면', '701점 이상만 승인했다면', "
                "'다중채무 3개 이상을 막았다면', 'DSR 40~50%를 막았다면', '한도를 200만원으로 줄였다면'. "
                "기준을 완화하는 경우는 거절된 신청자의 성과를 알 수 없어 계산하지 않습니다.")
    r = _call(calls, "simulate_tightening", simulate_tightening, orig_from=f, orig_to=t, scope=seg, action=action)
    b, s, d = r["baseline"], r["scenario"], r["delta"]
    grid = ", ".join(f"조달 {g['funding_rate_pct']}%·회수 {g['sell_recovery_pct']}% → {g['net_change_el_eok']:+}억"
                     for g in r["sensitivity_net_change_el_eok"])
    lines = [
        f"심사기준 조정 시뮬레이션 (simulate_tightening, 취급 {f}~{t}, 범위 {seg or '전체'}, 조치 {action})",
        "",
        f"결론: {r['verdict']}",
        f"- 취급 건수 {b['n_loans']}→{s['n_loans']}건 ({d['n_loans_cut']}), 취급액 {d['orig_amount_cut_eok']:+}억원"
        f" (중금리 해당분 {d['midrate_orig_cut_eok']:+}억원)",
        f"- 포기 이자 {d['forgone_interest_eok']:+}억원, 절감 조달·변동비 {d['saved_funding_and_variable_cost_eok']:+}억원",
        f"- 피한 손실: 충당금 기준 {d['avoided_loss_provision_basis_eok']:+}억원 / 기대손실 기준 {d['avoided_loss_el_basis_eok']:+}억원",
        f"- 공헌이익 변화: 충당금 기준 {d['net_contribution_change_provision_eok']:+}억원 / 기대손실 기준 {d['net_contribution_change_el_eok']:+}억원",
        f"- 초기연체율(MOB 3): {b['early_delinquency_mob3_pct']}% → {s['early_delinquency_mob3_pct']}%",
        f"- 민감도(기대손실 기준): {grid}",
    ]
    mr = r.get("mature_reference")
    if mr and "delta" in mr:
        lines.append(f"- 성숙 코호트 참고({mr['orig_from']}~{mr['orig_to']}, 평균 {mr['avg_observed_months']}개월 관측): "
                     f"공헌이익 {mr['delta']['net_contribution_change_el_eok']:+}억원. {mr['verdict']}")
        if (mr["delta"]["net_contribution_change_el_eok"] > 0) != (d["net_contribution_change_el_eok"] > 0):
            lines.append("  → 이상 징후 기간과 평상시의 결론이 반대입니다. 상시 기준 변경이 아니라 해당 기간·세그먼트에 한정한 "
                         "한시적 조치로 검토하는 것이 맞습니다.")
    lines += ["", "주의:"] + [f"- {w}" for w in r["warnings"]]
    return "\n".join(lines)
