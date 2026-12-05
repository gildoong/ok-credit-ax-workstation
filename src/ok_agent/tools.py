"""미리 검증한 읽기 전용 조회 함수.

LLM은 SQL을 직접 쓰지 않는다. 아래 함수 중 하나를 골라 정해진 인자만 넘긴다.
- DB는 읽기 전용(mode=ro)으로 연다.
- 모든 인자는 화이트리스트·형식 검사를 통과해야 한다.
- 결과는 집계값만 돌려주며, 표본 5건 미만 칸은 수치를 가린다(내규 제6조).
각 함수의 결과는 tests/test_tools.py 에서 pandas 독립 계산과 대조한다.
"""
from __future__ import annotations

import math
import os
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.environ.get("OK_DB_PATH", ROOT / "data" / "ok_synthetic.db"))
MIN_CELL = 5  # 내규 제6조: 표본 5건 미만은 비공개

DIMENSIONS = {
    "product": "l.product_code",
    "channel": "l.channel",
    "credit_band": "b.credit_band",
    "multi_debt_cnt_band": "b.multi_debt_cnt_band",
    "dsr_band": "l.dsr_band",
    "job_type": "b.job_type",
    "age_band": "b.age_band",
}
PRODUCTS = ("P01", "P02", "P03", "P04", "P05")
CHANNELS = ("대출비교플랫폼", "모바일앱", "영업점·대출모집인")
CREDIT_BANDS = ("≤600", "601-700", "701-800", "801-900", "900+")
MONTH_RE = re.compile(r"^20\d\d-(0[1-9]|1[0-2])$")


class ToolInputError(ValueError):
    """잘못된 인자. 에이전트에는 오류 메시지로 돌려준다."""


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


@lru_cache(maxsize=1)
def data_range() -> tuple[str, str]:
    with _connect() as con:
        r = con.execute("SELECT MIN(month), MAX(month) FROM loan_monthly").fetchone()
    return r[0], r[1]


def _month(value: Any, name: str) -> str:
    if not isinstance(value, str) or not MONTH_RE.match(value):
        raise ToolInputError(f"{name}는 'YYYY-MM' 형식이어야 합니다: {value!r}")
    lo, hi = data_range()
    if not (lo <= value <= hi):
        raise ToolInputError(f"{name}={value}는 데이터 기간({lo}~{hi}) 밖입니다.")
    return value


def _enum(value: Any, allowed: tuple[str, ...], name: str) -> str | None:
    if value in (None, "", "전체", "null", "None"):
        return None
    if value not in allowed:
        raise ToolInputError(f"{name}는 {allowed} 중 하나여야 합니다: {value!r}")
    return value


def _filters(product=None, channel=None, credit_band=None) -> tuple[str, list]:
    clauses, params = [], []
    for col, val, allowed, name in [
        ("l.product_code", product, PRODUCTS, "product"),
        ("l.channel", channel, CHANNELS, "channel"),
        ("b.credit_band", credit_band, CREDIT_BANDS, "credit_band"),
    ]:
        v = _enum(val, allowed, name)
        if v is not None:
            clauses.append(f"{col} = ?")
            params.append(v)
    return (" AND " + " AND ".join(clauses)) if clauses else "", params


def _mask(rows: list[dict], n_key: str = "n_loans") -> list[dict]:
    for r in rows:
        if r.get(n_key, 0) < MIN_CELL:
            for k in list(r):
                if k.endswith("_pct") or k.startswith("balance") or k.startswith("provision"):
                    r[k] = None
            r["note"] = f"표본 {MIN_CELL}건 미만 비공개"
    return rows


def _pct(num, den) -> float | None:
    return None if not den else round(100.0 * num / den, 2)


# ---------------------------------------------------------------------------
def portfolio_trend(start_month: str, end_month: str, product: str | None = None,
                    channel: str | None = None, credit_band: str | None = None) -> dict:
    """월말 연체율(잔액·건수), 고정이하여신비율, 잔액 추이."""
    s, e = _month(start_month, "start_month"), _month(end_month, "end_month")
    if s > e:
        raise ToolInputError("start_month가 end_month보다 늦습니다.")
    where, params = _filters(product, channel, credit_band)
    sql = f"""
        SELECT m.month,
               COUNT(*) AS n_loans,
               SUM(m.balance) AS balance,
               SUM(CASE WHEN m.dpd >= 30 THEN m.balance ELSE 0 END) AS del_balance,
               SUM(CASE WHEN m.dpd >= 30 THEN 1 ELSE 0 END) AS del_cnt,
               SUM(CASE WHEN m.status IN ('고정','회수의문','추정손실') THEN m.balance ELSE 0 END) AS npl_balance,
               SUM(m.provision_amount) AS provision
        FROM loan_monthly m JOIN loans l USING(loan_id) JOIN borrowers b USING(borrower_id)
        WHERE m.is_closed = 0 AND m.month BETWEEN ? AND ? {where}
        GROUP BY m.month ORDER BY m.month"""
    with _connect() as con:
        rows = [dict(r) for r in con.execute(sql, [s, e, *params])]
    out = [dict(month=r["month"], n_loans=r["n_loans"], balance_eok=round(r["balance"] / 1e8, 2),
                delinquency_balance_pct=_pct(r["del_balance"], r["balance"]),
                delinquency_count_pct=_pct(r["del_cnt"], r["n_loans"]),
                npl_ratio_pct=_pct(r["npl_balance"], r["balance"]),
                provision_eok=round(r["provision"] / 1e8, 2)) for r in rows]
    return dict(definition="연체율=30일 이상 연체(잔액/건수) ÷ 월말 잔존 대출. 고정이하=고정+회수의문+추정손실 잔액 비율",
                filters=dict(product=product, channel=channel, credit_band=credit_band),
                rows=_mask(out))


def segment_breakdown(month: str, by: str, product: str | None = None,
                      channel: str | None = None, credit_band: str | None = None) -> dict:
    """특정 월말 기준 세그먼트별 잔액 비중과 연체율."""
    m = _month(month, "month")
    if by not in DIMENSIONS:
        raise ToolInputError(f"by는 {tuple(DIMENSIONS)} 중 하나여야 합니다: {by!r}")
    where, params = _filters(product, channel, credit_band)
    col = DIMENSIONS[by]
    sql = f"""
        SELECT {col} AS segment, COUNT(*) AS n_loans, SUM(m.balance) AS balance,
               SUM(CASE WHEN m.dpd >= 30 THEN m.balance ELSE 0 END) AS del_balance,
               SUM(CASE WHEN m.dpd >= 30 THEN 1 ELSE 0 END) AS del_cnt,
               SUM(CASE WHEN m.status IN ('고정','회수의문','추정손실') THEN m.balance ELSE 0 END) AS npl_balance
        FROM loan_monthly m JOIN loans l USING(loan_id) JOIN borrowers b USING(borrower_id)
        WHERE m.is_closed = 0 AND m.month = ? {where}
        GROUP BY {col} ORDER BY {col}"""
    with _connect() as con:
        rows = [dict(r) for r in con.execute(sql, [m, *params])]
    total = sum(r["balance"] for r in rows) or 1
    out = [dict(segment=r["segment"], n_loans=r["n_loans"],
                balance_share_pct=_pct(r["balance"], total),
                delinquency_balance_pct=_pct(r["del_balance"], r["balance"]),
                delinquency_count_pct=_pct(r["del_cnt"], r["n_loans"]),
                npl_ratio_pct=_pct(r["npl_balance"], r["balance"])) for r in rows]
    return dict(month=m, by=by, filters=dict(product=product, channel=channel, credit_band=credit_band),
                rows=_mask(out))


def vintage_early_delinquency(orig_from: str, orig_to: str, by: list[str] | None = None,
                              mob: int = 3, product: str | None = None,
                              channel: str | None = None, credit_band: str | None = None,
                              _raw: bool = False) -> dict:
    """취급월 코호트별 초기연체율(MOB 시점 30일 이상 연체 건수 비율)."""
    f, t = _month(orig_from, "orig_from"), _month(orig_to, "orig_to")
    if f > t:
        raise ToolInputError("orig_from이 orig_to보다 늦습니다.")
    if not isinstance(mob, int) or not 1 <= mob <= 12:
        raise ToolInputError("mob은 1~12 정수여야 합니다.")
    by = by or []
    if not isinstance(by, list) or any(d not in ("product", "channel", "credit_band") for d in by):
        raise ToolInputError("by는 ['product','channel','credit_band']의 부분집합이어야 합니다.")
    where, params = _filters(product, channel, credit_band)
    cols = [DIMENSIONS[d] for d in by]
    sel = "".join(f", {c} AS {d}" for c, d in zip(cols, by))
    grp = "".join(f", {c}" for c in cols)
    sql = f"""
        SELECT l.orig_month {sel}, COUNT(*) AS n_loans,
               SUM(CASE WHEN m.dpd >= 30 THEN 1 ELSE 0 END) AS del_cnt
        FROM loans l JOIN borrowers b USING(borrower_id)
        JOIN loan_monthly m ON m.loan_id = l.loan_id AND m.mob = ? AND m.is_closed = 0
        WHERE l.orig_month BETWEEN ? AND ? {where}
        GROUP BY l.orig_month {grp} ORDER BY l.orig_month {grp}"""
    with _connect() as con:
        rows = [dict(r) for r in con.execute(sql, [mob, f, t, *params])]
    if _raw:
        return rows
    out = []
    for r in rows:
        d = {k: r[k] for k in ["orig_month", *by]}
        d.update(n_loans=r["n_loans"], early_delinquency_pct=_pct(r["del_cnt"], r["n_loans"]))
        out.append(d)
    return dict(definition=f"취급 후 {mob}개월(MOB {mob}) 월말에 30일 이상 연체 중인 건수 ÷ 그 시점 잔존 건수. "
                           "MOB 시점 전에 중도상환·완제된 대출은 분모에서 빠진다.",
                mob=mob, by=by, filters=dict(product=product, channel=channel, credit_band=credit_band),
                rows=_mask(out))


def delinquency_flow(month: str) -> dict:
    """해당 월의 연체율 변동 원인 분해: 신규연체 유입, 연체 해소, 매각·상각, 신용 믹스."""
    m = _month(month, "month")
    sql = """
        SELECT m.event_type, COUNT(*) AS n, SUM(m.balance) AS bal_after
        FROM loan_monthly m WHERE m.month = ? GROUP BY m.event_type"""
    # 매각·상각은 해당 월 잔액이 0으로 기록되므로 직전 월 잔액으로 규모를 잰다.
    sql_closed = """
        SELECT cur.event_type, COUNT(*) AS n, SUM(prev.balance) AS bal_before
        FROM loan_monthly cur JOIN loan_monthly prev
          ON prev.loan_id = cur.loan_id AND prev.mob = cur.mob - 1
        WHERE cur.month = ? AND cur.event_type IN ('매각','상각','중도상환','정상완제')
        GROUP BY cur.event_type"""
    sql_mix = """
        SELECT SUM(CASE WHEN b.credit_band IN ('701-800','801-900','900+') THEN m.balance ELSE 0 END) * 1.0
               / SUM(m.balance) AS high_share
        FROM loan_monthly m JOIN loans l USING(loan_id) JOIN borrowers b USING(borrower_id)
        WHERE m.month = ? AND m.is_closed = 0"""
    with _connect() as con:
        ev = {r["event_type"]: dict(r) for r in con.execute(sql, [m])}
        cl = {r["event_type"]: dict(r) for r in con.execute(sql_closed, [m])}
        mix = con.execute(sql_mix, [m]).fetchone()["high_share"]
    def eok(x): return round((x or 0) / 1e8, 2)
    lo, _ = data_range()
    first_month = m == lo
    return dict(
        month=m,
        caveat=("데이터 첫 달이라 직전 월 잔액이 없어 매각·상각·중도상환 규모를 잴 수 없습니다(0으로 표시)."
                if first_month else None),
        new_delinquency=dict(n=ev.get("신규연체", {}).get("n", 0), balance_eok=eok(ev.get("신규연체", {}).get("bal_after"))),
        cured=dict(n=ev.get("연체해소", {}).get("n", 0), balance_eok=eok(ev.get("연체해소", {}).get("bal_after"))),
        sold_npl=dict(n=cl.get("매각", {}).get("n", 0), balance_eok=eok(cl.get("매각", {}).get("bal_before"))),
        written_off=dict(n=cl.get("상각", {}).get("n", 0), balance_eok=eok(cl.get("상각", {}).get("bal_before"))),
        prepaid=dict(n=cl.get("중도상환", {}).get("n", 0), balance_eok=eok(cl.get("중도상환", {}).get("bal_before"))),
        new_loans=dict(n=ev.get("신규취급", {}).get("n", 0), balance_eok=eok(ev.get("신규취급", {}).get("bal_after"))),
        high_credit_balance_share_pct=round(100 * (mix or 0), 2),
        note="매각·상각·중도상환 규모는 직전 월말 잔액 기준. 고신용 비중은 신용점수 701점 이상 차주의 잔액 비중.",
    )


def early_warning_scan(orig_from: str, orig_to: str, mob: int = 3, min_n: int = 30) -> dict:
    """내규 제3조 기준으로 상품×채널×신용점수 세그먼트의 초기연체 경보를 판정한다.

    결과가 조회 기간에 따라 달라지지 않도록 데이터 시작월부터 순서대로 판정하고,
    요청한 기간(orig_from~orig_to)의 결과만 돌려준다.
    - 기준선: 같은 세그먼트의 직전 6개월(이미 경보·주의가 난 코호트는 제외)
    - 유의성: 이항검정 p값에 취급월별 Benjamini-Hochberg 보정(FDR 5%)
    """
    f, t = _month(orig_from, "orig_from"), _month(orig_to, "orig_to")
    if f > t:
        raise ToolInputError("orig_from이 orig_to보다 늦습니다.")
    if not isinstance(mob, int) or not 1 <= mob <= 12:
        raise ToolInputError("mob은 1~12 정수여야 합니다.")
    if not isinstance(min_n, int) or min_n < 10:
        raise ToolInputError("min_n은 10 이상 정수여야 합니다.")
    lo, _ = data_range()
    full = vintage_early_delinquency(lo, t, by=["product", "channel", "credit_band"], mob=mob, _raw=True)
    port = {r["orig_month"]: _pct(r["del_cnt"], r["n_loans"])
            for r in vintage_early_delinquency(lo, t, mob=mob, _raw=True)}
    by_month: dict[str, list[dict]] = {}
    for r in full:
        by_month.setdefault(r["orig_month"], []).append(r)

    history: dict[tuple, dict[str, dict]] = {}   # 세그먼트별 지난 코호트
    flagged: dict[tuple, set[str]] = {}          # 세그먼트별 경보·주의 코호트(기준선 제외용)
    run: dict[tuple, tuple[str, int]] = {}       # 세그먼트별 (마지막 경보월, 연속 개월)
    alerts = []
    for om in sorted(by_month):
        cands = []
        for r in by_month[om]:
            seg = (r["product"], r["channel"], r["credit_band"])
            past = history.setdefault(seg, {})
            prior = [past[p] for p in _range(_shift(om, -6), _shift(om, -1))
                     if p in past and p not in flagged.get(seg, set())]
            pn = sum(x["n_loans"] for x in prior)
            prior_pct = _pct(sum(x["del_cnt"] for x in prior), pn)
            port_pct = port.get(om)
            rate = _pct(r["del_cnt"], r["n_loans"])
            use_prior = prior_pct is not None and pn >= min_n
            ref = prior_pct if use_prior else port_pct
            p_value = _binom_tail(r["del_cnt"], r["n_loans"], ref / 100) if ref else None
            cands.append(dict(seg=seg, r=r, rate=rate, prior_pct=prior_pct, pn=pn, port_pct=port_pct,
                              use_prior=use_prior, ref=ref, p=p_value))
            past[om] = r
        # 취급월 단위 BH 보정: 표본·건수 조건을 넘은 검정만 검정군에 넣는다
        # 검정군은 사전 조건(표본 수)만으로 정한다. 연체 5건 조건은 최종 판정에서 따로 본다.
        tested = [c for c in cands if c["r"]["n_loans"] >= min_n and c["p"] is not None]
        tested.sort(key=lambda c: c["p"])
        m = len(tested)
        cutoff = 0.0
        for i, c in enumerate(tested, 1):
            if c["p"] <= 0.05 * i / m:
                cutoff = c["p"]
        for c in cands:
            r, rate, seg = c["r"], c["rate"], c["seg"]
            sig = (c in tested and c["p"] <= cutoff and cutoff > 0 and c["p"] < 0.01
                   and r["del_cnt"] >= 5)
            level = None
            if r["n_loans"] < min_n:
                if c["ref"] and rate is not None and rate >= 2 * c["ref"] and r["del_cnt"] >= 3:
                    level = "관찰"
            elif c["use_prior"] and rate >= 2 * c["prior_pct"] and sig:
                level = "경보"
            elif not c["use_prior"] and c["port_pct"] and rate >= 2 * c["port_pct"] and sig:
                level = "주의"
            consec = 0
            if level in ("경보", "주의"):
                flagged.setdefault(seg, set()).add(om)
                last, cnt = run.get(seg, (None, 0))
                consec = cnt + 1 if last == _shift(om, -1) else 1
                run[seg] = (om, consec)
            if level and f <= om <= t:
                alerts.append(dict(level=level, product=seg[0], channel=seg[1], credit_band=seg[2],
                                   orig_month=om, n_loans=r["n_loans"], n_delinquent=r["del_cnt"],
                                   early_delinquency_pct=rate, prior_6m_pct=c["prior_pct"], prior_6m_n=c["pn"],
                                   portfolio_pct=c["port_pct"],
                                   p_value=None if c["p"] is None else float(f"{c['p']:.2g}"),
                                   consecutive_months=consec))
    order = {"경보": 0, "주의": 1, "관찰": 2}
    alerts.sort(key=lambda a: (order[a["level"]], a["orig_month"], -(a["early_delinquency_pct"] or 0)))
    return dict(rule="내규 제3조: 경보=세그먼트 직전 6개월 기준선의 2배 이상, 표본≥min_n, 연체 5건 이상, "
                     "이항검정 p<0.01이면서 취급월별 BH 보정(FDR 5%)도 통과 / 주의=기준선 부족 시 전체 포트폴리오의 "
                     "2배 이상 + 같은 유의성 조건 / 관찰=표본<min_n 이지만 2배 이상·연체 3건 이상. "
                     "consecutive_months=해당 취급월까지 연속으로 경보·주의가 난 개월 수",
                orig_from=f, orig_to=t, mob=mob, min_n=min_n, alerts=alerts[:40], n_alerts=len(alerts))


def product_catalog() -> dict:
    """상품 기준(금리·한도·기간·대상). 표시명은 OK_DISPLAY_NAMES=real|alias 로 바꾼다."""
    mode = os.environ.get("OK_DISPLAY_NAMES", "real")
    with _connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM product_catalog ORDER BY product_code")]
    for r in rows:
        r["display_name"] = r["real_name"] if mode == "real" else r["alias_name"]
        r.pop("alias_name" if mode == "real" else "real_name")
    return dict(rows=rows, note="합성 데이터용 상품 기준. 실제 조건은 공식 상품설명서 확인.")


def data_info() -> dict:
    lo, hi = data_range()
    with _connect() as con:
        meta = dict(con.execute("SELECT * FROM meta_snapshot").fetchone())
    return dict(month_range=[lo, hi], **meta,
                dimensions=list(DIMENSIONS), products=PRODUCTS, channels=CHANNELS, credit_bands=CREDIT_BANDS)


def _binom_tail(k: int, n: int, p: float) -> float:
    """P(X >= k), X ~ Binomial(n, p). 기준률 대비 이번 코호트 연체 건수가 우연일 확률."""
    if p <= 0:
        return 0.0 if k > 0 else 1.0
    if p >= 1:
        return 1.0
    lp, lq = math.log(p), math.log1p(-p)
    terms = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq
             for i in range(k, n + 1)]
    mx = max(terms)
    return min(1.0, math.exp(mx) * sum(math.exp(t - mx) for t in terms))


# ---- 날짜 도우미 -----------------------------------------------------------
def _shift(month: str, k: int) -> str:
    y, m = map(int, month.split("-"))
    idx = y * 12 + (m - 1) + k
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def _range(a: str, b: str) -> list[str]:
    out, cur = [], a
    while cur <= b:
        out.append(cur)
        cur = _shift(cur, 1)
    return out




TOOL_FUNCS = {
    "data_info": data_info,
    "portfolio_trend": portfolio_trend,
    "segment_breakdown": segment_breakdown,
    "vintage_early_delinquency": vintage_early_delinquency,
    "delinquency_flow": delinquency_flow,
    "early_warning_scan": early_warning_scan,
    "product_catalog": product_catalog,
}
