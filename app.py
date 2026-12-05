"""여신 모니터링 AI 에이전트 시연 화면.

실행: .venv/bin/streamlit run app.py
"""
from __future__ import annotations

import json
import os

import pandas as pd
import streamlit as st

from src.ok_agent import tools as T
from src.ok_agent.whatif import simulate_tightening
from src.ok_agent.agent import LOG_PATH, ask, has_credentials, resolve_mode

st.set_page_config(page_title="여신 모니터링 AI 에이전트", layout="wide")

st.title("여신 심사·모니터링 실무자용 AI 조회·진단 에이전트")
st.warning("합성 데이터 기반 PoC입니다. 실제 OK저축은행 데이터가 아니며, 최종 판단은 담당자가 합니다.", icon="⚠️")

with st.sidebar:
    st.header("설정")
    mode = st.radio("응답 모드", ["auto", "claude", "gemini", "offline"], index=0,
                    help="auto: Claude 키 → Gemini 키 순으로 있는 쪽 사용(OK_LLM_PROVIDER로 선호 변경), 둘 다 없으면 오프라인")
    st.caption(f"Claude 키: {'있음' if has_credentials('claude') else '없음'} · "
               f"Gemini 키: {'있음' if has_credentials('gemini') else '없음'} → auto는 {resolve_mode('auto')} 모드")
    names = st.radio("상품 표시명", ["real", "alias"], index=0, help="alias: 가명 표시(외부 공개용)")
    os.environ["OK_DISPLAY_NAMES"] = names
    lo, hi = T.data_range()
    st.caption(f"데이터 기간: {lo} ~ {hi}")
    st.divider()
    st.markdown("**예시 질문**")
    examples = [
        "2026년 11월 월간 모니터링 보고서 만들어줘",
        "최근 취급분에서 초기연체 이상 징후가 있는 세그먼트를 찾아줘",
        "2025년 12월 연체율이 왜 떨어졌어?",
        "2026년 9월 기준 신용점수 구간별 연체율에서 가장 높은 구간은?",
        "요주의는 연체 며칠부터 분류돼?",
        "최근 경보 세그먼트에 심사기준을 조였다면 어땠을까?",
        "연체 중인 고객 명단 뽑아줘",
    ]
    for ex in examples:
        if st.button(ex, width="stretch"):
            st.session_state["pending"] = ex

tab_ask, tab_dash, tab_log = st.tabs(["질문하기", "포트폴리오 현황", "감사 로그"])

with tab_ask:
    st.session_state.setdefault("history", [])
    for h in st.session_state["history"]:
        with st.chat_message("user"):
            st.write(h["q"])
        with st.chat_message("assistant"):
            st.markdown(h["answer"])
            st.caption(f"모드: {h['mode']} · 호출한 도구: {', '.join(h['tools']) or '없음'}"
                       + (" · 가드레일 거절" if h["refused"] else ""))
    q = st.chat_input("예: 2026년 9월 연체율이 왜 떨어졌어?") or st.session_state.pop("pending", None)
    if q:
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant"):
            with st.spinner("검증된 조회 함수로 확인하는 중..."):
                r = ask(q, mode)
            st.markdown(r["answer"])
            tools_used = [c["name"] for c in r["tool_calls"]]
            st.caption(f"모드: {r['mode']} · 호출한 도구: {', '.join(tools_used) or '없음'}"
                       + (" · 가드레일 거절" if r["refused"] else ""))
        st.session_state["history"].append(dict(q=q, answer=r["answer"], mode=r["mode"], tools=tools_used,
                                                refused=r["refused"]))

with tab_dash:
    c1, c2 = st.columns([2, 1])
    with c1:
        st.subheader("월말 연체율·고정이하여신비율 추이 (잔액 기준)")
        tr = pd.DataFrame(T.portfolio_trend(lo, hi)["rows"]).set_index("month")
        st.line_chart(tr[["delinquency_balance_pct", "npl_ratio_pct"]].rename(
            columns={"delinquency_balance_pct": "연체율(30일+, %)", "npl_ratio_pct": "고정이하여신비율(%)"}))
        st.caption("3·6·9·12월 하락은 분기말 NPL 매각 효과가 섞여 있습니다(내규 제4조).")
    with c2:
        month = st.selectbox("원인 분해 월", list(tr.index)[::-1], index=0)
        f = T.delinquency_flow(month)
        st.metric("연체율(잔액)", f"{tr.loc[month, 'delinquency_balance_pct']}%")
        st.metric("신규연체 유입", f"{f['new_delinquency']['n']}건", f"{f['new_delinquency']['balance_eok']}억원",
                  delta_color="off")
        st.metric("NPL 매각 + 상각", f"{f['sold_npl']['n'] + f['written_off']['n']}건",
                  f"{round(f['sold_npl']['balance_eok'] + f['written_off']['balance_eok'], 2)}억원", delta_color="off")
        st.metric("고신용(701점+) 잔액 비중", f"{f['high_credit_balance_share_pct']}%")
        if f.get("caveat"):
            st.caption(f["caveat"])

    st.subheader("세그먼트별 연체율")
    by = st.selectbox("기준", list(T.DIMENSIONS), index=2)
    seg = pd.DataFrame(T.segment_breakdown(month, by)["rows"])
    st.dataframe(seg, hide_index=True, width="stretch")

    st.subheader("조기경보 (내규 제3조, MOB 3)")
    last_obs = T._shift(hi, -3)
    a, b = st.select_slider("취급월 범위", options=T._range(lo, last_obs),
                            value=(T._shift(last_obs, -7), last_obs))
    w = T.early_warning_scan(a, b)
    al = pd.DataFrame(w["alerts"])
    if al.empty:
        st.info("기준을 넘은 세그먼트가 없습니다.")
    else:
        st.dataframe(al, hide_index=True, width="stretch")
    st.caption(w["rule"])

    st.subheader("심사기준 조정 시뮬레이션 (조이는 방향만)")
    st.caption("조기경보 세그먼트에서 기준을 조였다면 피했을 손실과 포기했을 이자를 공헌이익으로 비교합니다. "
               "가정: OK 예수금 평균금리 3.17%(신규 4.30%), 금융권 개인 연체채권 매각가율 50.4%(스트레스 30%).")
    c1, c2, c3 = st.columns(3)
    months_all = T._range(lo, T._shift(hi, -3))
    with c1:
        wf, wt = st.select_slider("취급월", options=months_all, value=("2026-03", "2026-05"), key="wi_m")
        w_prod = st.selectbox("상품", [None, *T.PRODUCTS], index=2, key="wi_p")
    with c2:
        w_band = st.selectbox("신용점수 구간", [None, *T.CREDIT_BANDS], index=2, key="wi_b")
        lever = st.selectbox("조치", ["채널 차단", "신용점수 하한", "다중채무 3개+ 차단", "DSR 40~50% 차단", "한도 상한"], key="wi_l")
    with c3:
        if lever == "채널 차단":
            act = {"exclude_channel": st.selectbox("차단할 채널", T.CHANNELS, key="wi_c")}
        elif lever == "신용점수 하한":
            act = {"min_credit_band": st.selectbox("이 구간 이상만 승인", T.CREDIT_BANDS[1:], key="wi_f")}
        elif lever == "다중채무 3개+ 차단":
            act = {"exclude_multi_debt_3plus": True}
        elif lever == "DSR 40~50% 차단":
            act = {"exclude_dsr_40_50": True}
        else:
            act = {"max_amount": int(st.number_input("1건당 한도 상한(만원)", 10, 10000, 200, key="wi_a")) * 10_000}
    if st.button("시뮬레이션 실행", key="wi_run"):
        try:
            r = simulate_tightening(wf, wt, scope={"product": w_prod, "credit_band": w_band}, action=act)
            {"up": st.success, "down": st.warning}.get(r["direction"], st.info)(r["verdict"])
            d = r["delta"]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("공헌이익 변화(기대손실 기준)", f"{d['net_contribution_change_el_eok']:+.3f}억원")
            m2.metric("피한 손실(기대손실 기준)", f"{d['avoided_loss_el_basis_eok']:+.3f}억원")
            m3.metric("포기 이자", f"{d['forgone_interest_eok']:+.3f}억원")
            m4.metric("취급 건수 변화", f"{d['n_loans_cut']:+}건")
            st.dataframe(pd.DataFrame({"기준안": r["baseline"], "조정안": r["scenario"]}), width="stretch")
            st.dataframe(pd.DataFrame(r["sensitivity_net_change_el_eok"]), hide_index=True, width="stretch")
            if "mature_reference" in r and "delta" in r["mature_reference"]:
                mr = r["mature_reference"]
                st.info(f"성숙 코호트 참고({mr['orig_from']}~{mr['orig_to']}): 공헌이익 "
                        f"{mr['delta']['net_contribution_change_el_eok']:+.3f}억원. {mr['verdict']}")
            for w in r["warnings"]:
                st.caption("⚠️ " + w)
        except T.ToolInputError as e:
            st.error(str(e))

with tab_log:
    st.subheader("질의 감사 로그 (최근 50건)")
    if LOG_PATH.exists():
        rows = [json.loads(line) for line in LOG_PATH.read_text(encoding="utf-8").splitlines()[-50:]]
        df = pd.DataFrame([dict(시각=r["ts"], 모드=r.get("mode"), 거절=r.get("refused"), 질문=r["question"],
                                도구=", ".join(c["name"] for c in r.get("tool_calls", []))) for r in rows[::-1]])
        st.dataframe(df, hide_index=True, width="stretch")
    else:
        st.info("아직 로그가 없습니다.")
