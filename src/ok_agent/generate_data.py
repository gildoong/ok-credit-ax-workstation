"""합성 개인신용대출 포트폴리오 생성기.

모든 값은 합성이다. 실제 OK저축은행 고객·대출 데이터가 아니다.
공개 공시·상품 안내·감독규정에서 구조와 규모감만 가져왔고, 나머지는 가정값이다.
근거와 가정 목록: docs/01_research_and_data_design.md
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261205
N_LOANS = 45_000

# 시뮬레이션은 2022-07부터 돌려 잔액·연체 재고를 쌓고(burn-in), 2024-01 ~ 2026-11 월말만 저장한다.
MONTHS = pd.period_range("2022-07", "2026-11", freq="M")
OUTPUT_FROM = pd.Period("2024-01", "M")
N_MONTHS = len(MONTHS)
LAST_ORIG_IDX = N_MONTHS - 1  # 2026-11

# ---- 상품 카탈로그 --------------------------------------------------------
# 금리·한도·기간 범위는 [공개] 상품 안내 기준. 비중·상환방식 세부는 [가정].
PRODUCTS = {
    "P01": dict(real_name="OK론", alias="일반 신용대출 A", repay="원리금균등",
                rate_min=12.62, rate_max=19.99, amt_min=1_000_000, amt_max=100_000_000,
                terms=[24, 36, 48, 60], eligibility="일반 개인", risk_mult=1.00),
    "P02": dict(real_name="마이너스OK론", alias="소액 한도대출 B", repay="한도대출",
                rate_min=13.16, rate_max=19.99, amt_min=100_000, amt_max=5_000_000,
                terms=[12], eligibility="일반 개인(소액)", risk_mult=1.15),
    "P03": dict(real_name="OK한도우대론", alias="우수고객 신용대출 C", repay="원리금균등",
                rate_min=12.62, rate_max=17.50, amt_min=3_000_000, amt_max=100_000_000,
                terms=[12, 24, 36, 60], eligibility="신용점수 701점 이상", risk_mult=0.85),
    "P04": dict(real_name="Hi-OK론", alias="외국인 근로자 신용대출 D", repay="원리금균등",
                rate_min=14.23, rate_max=19.99, amt_min=1_000_000, amt_max=60_000_000,
                terms=[24, 36], eligibility="외국인 근로자", risk_mult=1.05),
    "P05": dict(real_name="성실상환OK론_신용", alias="회생 성실상환자 신용대출 E", repay="원리금균등",
                rate_min=14.23, rate_max=18.99, amt_min=1_000_000, amt_max=50_000_000,
                terms=[36, 48, 60], eligibility="개인회생 인가 후 4회차 이상 납부", risk_mult=1.20),
}

CREDIT_BANDS = ["≤600", "601-700", "701-800", "801-900", "900+"]
BAND_WEIGHTS = [0.15, 0.38, 0.30, 0.13, 0.04]          # [가정] 저축은행 중·저신용 중심
BAND_RATE = {"≤600": 19.3, "601-700": 16.25, "701-800": 14.6, "801-900": 13.4, "900+": 12.8}
# 정상 → 30일+ 진입 월 확률 [가정]
BAND_HAZARD = {"≤600": 0.040, "601-700": 0.020, "701-800": 0.0095, "801-900": 0.0038, "900+": 0.0015}
BAND_PREPAY = {"≤600": 0.012, "601-700": 0.018, "701-800": 0.024, "801-900": 0.030, "900+": 0.030}

CHANNELS = ["대출비교플랫폼", "모바일앱", "영업점·대출모집인"]
CHANNEL_WEIGHTS = [0.48, 0.37, 0.15]
CHANNEL_MULT = {"대출비교플랫폼": 1.15, "모바일앱": 1.00, "영업점·대출모집인": 1.05}

MULTI_DEBT = ["1개", "2개", "3개+"]
MULTI_DEBT_MULT = {"1개": 0.85, "2개": 1.00, "3개+": 1.35}

# 건전성 분류: 연체 개월 수(k)로 근사 [가정]. 감독규정 원문은 차주 상환능력·회수예상가액을 종합 판단한다.
#   k=0 정상(<30일) / 1~2 요주의(30~89일) / 3~5 고정(90~179일) / 6~11 회수의문(180~359일) / 12+ 추정손실(360일+)
PROVISION = {"정상": 0.01, "요주의": 0.10, "고정": 0.20, "회수의문": 0.55, "추정손실": 1.00}  # [공개] 가계 최소 적립률

# 이상 징후 [가정, 평가용 정답]: 소액 한도대출 × 대출비교플랫폼 × 601-700 × 2026-03~05 취급분의 초기 연체 급증
ANOMALY = dict(product="P02", channel="대출비교플랫폼", band="601-700",
               orig_from="2026-03", orig_to="2026-05", mob_max=5, mult=6.0)


def status_of(k: np.ndarray) -> np.ndarray:
    out = np.full(k.shape, "정상", dtype=object)
    out[(k >= 1) & (k <= 2)] = "요주의"
    out[(k >= 3) & (k <= 5)] = "고정"
    out[(k >= 6) & (k <= 11)] = "회수의문"
    out[k >= 12] = "추정손실"
    return out


def macro_mult(period: pd.Period) -> float:
    """[가정] 업권 흐름: 2024 악화 → 2025 안정 → 2026 개선. 연도 경계에서 선형 보간."""
    t = (period.year - 2024) + (period.month - 1) / 12
    return float(np.interp(t, [-2, 0, 1, 2, 3], [1.0, 1.25, 1.05, 0.88, 0.85]))


def mob_curve(mob: np.ndarray) -> np.ndarray:
    """[가정] 신용대출 초기 연체는 MOB 3~9에 몰린다."""
    return np.interp(mob, [1, 3, 6, 9, 18, 36, 120], [0.55, 1.25, 1.35, 1.2, 0.95, 0.8, 0.7])


def build(seed: int = SEED, n: int = N_LOANS):
    rng = np.random.default_rng(seed)

    # ---- 취급월: 2026년 비중을 약간 높여 대출 증가(공시상 +8.7%) 흐름을 반영 ----
    orig_w = np.linspace(0.85, 1.15, LAST_ORIG_IDX + 1)
    orig_idx = rng.choice(LAST_ORIG_IDX + 1, size=n, p=orig_w / orig_w.sum())

    # ---- 차주 속성 ----
    # [가정] 2026년에는 건전성 강화로 고신용 비중을 높여 '믹스 변화' 교란을 만든다.
    year_of = np.array([MONTHS[i].year for i in orig_idx])
    band = np.empty(n, dtype=object)
    for yr, shift in [(2022, 0.0), (2023, 0.0), (2024, 0.0), (2025, 0.02), (2026, 0.05)]:
        m = year_of == yr
        w = np.array(BAND_WEIGHTS) + np.array([-shift, -shift / 2, shift, shift / 2, 0])
        band[m] = rng.choice(CREDIT_BANDS, size=m.sum(), p=w / w.sum())

    is_foreign = rng.random(n) < 0.05
    is_rehab = (~is_foreign) & (rng.random(n) < 0.055) & np.isin(band, ["≤600", "601-700"])
    age_band = rng.choice(["20대", "30대", "40대", "50대", "60대+"], size=n, p=[0.22, 0.27, 0.24, 0.18, 0.09])
    age_band[is_foreign] = rng.choice(["20대", "30대", "40대"], size=is_foreign.sum(), p=[0.45, 0.4, 0.15])
    job_type = rng.choice(["직장인", "자영업", "프리랜서·기타"], size=n, p=[0.62, 0.23, 0.15])
    job_type[is_foreign] = "직장인"
    income_band = rng.choice(["~3천만", "3~5천만", "5~7천만", "7천만+"], size=n, p=[0.34, 0.39, 0.18, 0.09])
    region = rng.choice(["서울", "경기·인천", "부산·경남", "대구·경북", "충청", "호남", "강원·제주"],
                        size=n, p=[0.24, 0.30, 0.13, 0.09, 0.10, 0.09, 0.05])
    multi_debt = rng.choice(MULTI_DEBT, size=n, p=[0.30, 0.33, 0.37])
    multi_debt[np.isin(band, ["≤600"])] = rng.choice(MULTI_DEBT, size=(band == "≤600").sum(), p=[0.12, 0.28, 0.60])
    dsr_band = rng.choice(["~30%", "30~40%", "40~50%"], size=n, p=[0.42, 0.35, 0.23])

    # ---- 상품 (자격 조건 연동) ----
    product = np.empty(n, dtype=object)
    product[is_foreign] = "P04"
    product[is_rehab] = "P05"
    rest = ~(is_foreign | is_rehab)
    high = rest & np.isin(band, ["701-800", "801-900", "900+"])
    low = rest & ~high
    product[high] = rng.choice(["P01", "P02", "P03"], size=high.sum(), p=[0.52, 0.17, 0.31])
    product[low] = rng.choice(["P01", "P02"], size=low.sum(), p=[0.74, 0.26])

    channel = rng.choice(CHANNELS, size=n, p=CHANNEL_WEIGHTS)

    # ---- 금리·금액·기간 ----
    rate = np.array([BAND_RATE[b] for b in band]) + rng.normal(0, 0.8, n)
    rmin = np.array([PRODUCTS[p]["rate_min"] for p in product])
    rmax = np.array([PRODUCTS[p]["rate_max"] for p in product])
    rate = np.round(np.clip(rate, rmin, rmax), 2)

    med = {"P01": 12e6, "P02": 2.5e6, "P03": 25e6, "P04": 10e6, "P05": 8e6}
    band_amt = {"≤600": 0.6, "601-700": 0.85, "701-800": 1.1, "801-900": 1.35, "900+": 1.5}
    amount = np.array([med[p] for p in product]) * np.array([band_amt[b] for b in band])
    amount = amount * rng.lognormal(0, 0.45, n)
    amin = np.array([PRODUCTS[p]["amt_min"] for p in product])
    amax = np.array([PRODUCTS[p]["amt_max"] for p in product])
    amount = np.round(np.clip(amount, amin, amax), -4)
    term = np.array([rng.choice(PRODUCTS[p]["terms"]) for p in product])
    repay = np.array([PRODUCTS[p]["repay"] for p in product])
    is_revolving = repay == "한도대출"

    loans = pd.DataFrame(dict(
        loan_id=[f"L{i:06d}" for i in range(n)],
        borrower_id=[f"B{h:08x}" for h in rng.choice(2**32, size=n, replace=False)],
        product_code=product, channel=channel, orig_month=[str(MONTHS[i]) for i in orig_idx],
        amount=amount.astype(np.int64), credit_limit=np.where(is_revolving, amount, np.nan),
        rate=rate, term_months=term, repayment_type=repay, dsr_band=dsr_band,
    ))
    borrowers = pd.DataFrame(dict(
        borrower_id=loans.borrower_id, age_band=age_band, region=region, job_type=job_type,
        income_band=income_band, credit_band=band, is_foreign_worker=is_foreign.astype(int),
        is_rehab=is_rehab.astype(int), multi_debt_cnt_band=multi_debt,
    ))

    # ---- 월별 시뮬레이션 ----
    base_h = np.array([BAND_HAZARD[b] for b in band]) \
        * np.array([CHANNEL_MULT[c] for c in channel]) \
        * np.array([MULTI_DEBT_MULT[m] for m in multi_debt]) \
        * np.array([PRODUCTS[p]["risk_mult"] for p in product]) \
        * np.where(dsr_band == "40~50%", 1.15, np.where(dsr_band == "~30%", 0.9, 1.0))
    prepay_p = np.array([BAND_PREPAY[b] for b in band]) * np.where(is_revolving, 0.6, 1.0)

    orig_period = np.array([MONTHS[i] for i in orig_idx])
    anomaly = (product == ANOMALY["product"]) & (channel == ANOMALY["channel"]) & (band == ANOMALY["band"]) \
        & (orig_period >= pd.Period(ANOMALY["orig_from"], "M")) & (orig_period <= pd.Period(ANOMALY["orig_to"], "M"))

    r_month = rate / 100 / 12
    k = np.zeros(n, dtype=np.int64)          # 연체 개월 수
    active = np.zeros(n, dtype=bool)
    done = np.zeros(n, dtype=bool)
    paid = np.zeros(n, dtype=np.int64)        # 정상 납입 회차
    util = np.clip(rng.normal(0.75, 0.1, n), 0.4, 0.95)
    balance = np.zeros(n)
    close_month = np.full(n, None, dtype=object)
    close_reason = np.full(n, None, dtype=object)

    rows = []
    for mi, period in enumerate(MONTHS):
        new = (orig_idx == mi)
        active |= new
        balance[new & ~is_revolving] = amount[new & ~is_revolving]
        balance[new & is_revolving] = amount[new & is_revolving] * util[new & is_revolving]

        mob = mi - orig_idx
        live = active & ~done & (mob >= 1)
        event = np.full(n, "", dtype=object)
        event[new] = "신규취급"
        macro = macro_mult(period)

        u = rng.random(n)
        cur = live & (k == 0)
        # 1) 정상 → 중도상환 / 신규연체 / 정상유지
        h = base_h * macro * mob_curve(np.maximum(mob, 1))
        h = np.where(anomaly & (mob <= ANOMALY["mob_max"]), h * ANOMALY["mult"], h)
        prep = cur & (u < prepay_p)
        newdel = cur & ~prep & (u < prepay_p + h)
        stay = cur & ~prep & ~newdel
        # 2) 연체 → 치유 / 유지 / 악화
        dl = live & (k >= 1)
        cure_p = np.where(k == 1, 0.33, np.where(k == 2, 0.18, 0.05))
        hold_p = np.where(k <= 2, 0.20, 0.10)
        cure = dl & (u < cure_p)
        hold = dl & ~cure & (u < cure_p + hold_p)
        worse = dl & ~cure & ~hold

        k_before = k.copy()
        k[newdel] = 1
        k[cure] = 0
        k[worse] += 1
        event[prep] = "중도상환"
        event[newdel] = "신규연체"
        event[cure] = "연체해소"
        event[stay | hold] = "정상유지"
        event[hold] = "연체유지"
        event[worse] = "연체악화"

        # 정상 납입: 원리금균등 잔액 감소 / 한도대출 사용률 변동
        # 연체 해소(cure)는 밀린 회차까지 함께 갚는 것으로 본다: 이번 달 1회 + 밀린 k회
        pay = (stay | cure) & ~is_revolving
        n_pay = np.where(cure, k_before + 1, 1)
        for j in range(int(n_pay[pay].max()) if pay.any() else 0):
            sub = pay & (n_pay > j) & (paid < term)
            paid[sub] += 1
            pmt = amount[sub] * r_month[sub] / (1 - (1 + r_month[sub]) ** (-term[sub]))
            balance[sub] = np.maximum(balance[sub] * (1 + r_month[sub]) - pmt, 0)
        rv = (stay | cure) & is_revolving
        util[rv] = np.clip(util[rv] + rng.normal(0, 0.04, rv.sum()), 0.2, 1.0)
        balance[rv] = amount[rv] * util[rv]
        rv_bad = newdel & is_revolving  # 연체 진입 직전 한도 소진. 연체 중에는 한도 거래 정지
        util[rv_bad] = np.clip(util[rv_bad] + 0.08, 0, 1.0)
        balance[rv_bad] = amount[rv_bad] * util[rv_bad]

        # 3) 만기·완제
        matured = live & (k == 0) & ~is_revolving & ((paid >= term) | (balance < 1))
        rv_mature = live & ~prep & (k == 0) & is_revolving & (mob > 0) & (mob % 12 == 0) & (rng.random(n) < 0.30)
        fin = matured | rv_mature
        event[fin] = "정상완제"
        # 4) 매각(분기말, 180일+) / 상각(360일+) [가정]
        quarter_end = period.month in (3, 6, 9, 12)
        sell_rate = 0.70 if period.month == 12 else 0.50
        sell = live & quarter_end & (k >= 6) & (rng.random(n) < sell_rate)
        # 추정손실(360일+)은 분기말에 상각한다. 그 사이에는 잔존 포트폴리오에 추정손실로 남는다.
        writeoff = live & quarter_end & (k >= 12) & ~sell
        event[sell] = "매각"
        event[writeoff] = "상각"

        closing = prep | fin | sell | writeoff
        reason = np.select([prep, fin, sell, writeoff], ["중도상환", "정상완제", "매각", "상각"], default=None)

        snap = active & ~done & (period >= OUTPUT_FROM)
        st = status_of(k)
        bal_out = np.where(closing, 0.0, balance)
        prov_mult = np.where(multi_debt == "3개+", 1.3, 1.0)  # [가정] 다중채무 추가 적립 근사
        prov_rate = np.array([PROVISION[s] for s in st]) * prov_mult
        prov_rate = np.minimum(prov_rate, 1.0)
        idx = np.where(snap)[0]
        rows.append(pd.DataFrame(dict(
            loan_id=loans.loan_id.values[idx], month=str(period), mob=mob[idx],
            balance=np.round(bal_out[idx]).astype(np.int64), dpd=np.minimum(k[idx] * 30, 999),
            status=st[idx], provision_rate=np.round(prov_rate[idx], 4),
            provision_amount=np.round(bal_out[idx] * prov_rate[idx]).astype(np.int64),
            event_type=np.where(event[idx] == "", "정상유지", event[idx]),
            is_closed=closing[idx].astype(int),
        )))
        close_month[closing] = str(period)
        close_reason[closing] = reason[closing]
        done |= closing
        balance[closing] = 0

    monthly = pd.concat(rows, ignore_index=True)
    loans["close_month"] = close_month
    loans["close_reason"] = close_reason
    catalog = pd.DataFrame([dict(product_code=c, real_name=v["real_name"], alias_name=v["alias"],
                                 repayment_type=v["repay"], rate_min=v["rate_min"], rate_max=v["rate_max"],
                                 amount_min=v["amt_min"], amount_max=v["amt_max"],
                                 terms=",".join(map(str, v["terms"])), eligibility=v["eligibility"])
                            for c, v in PRODUCTS.items()])
    meta = pd.DataFrame([dict(data_as_of=str(MONTHS[-1]), generator_seed=seed, n_loans=n,
                              note="합성 데이터. 실제 OK저축은행 데이터가 아님. 근거: docs/01_research_and_data_design.md",
                              anomaly_answer=f"{ANOMALY}")])
    return borrowers, loans, monthly, catalog, meta


def write_sqlite(path: Path, **tables: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with sqlite3.connect(path) as con:
        for name, df in tables.items():
            df.to_sql(name, con, index=False)
        con.executescript("""
            CREATE INDEX ix_monthly_loan_mob ON loan_monthly(loan_id, mob);
            CREATE INDEX ix_monthly_month ON loan_monthly(month, is_closed);
            CREATE INDEX ix_monthly_mob ON loan_monthly(mob);
            CREATE UNIQUE INDEX ix_loans_id ON loans(loan_id);
            CREATE INDEX ix_loans_orig ON loans(orig_month);
            CREATE UNIQUE INDEX ix_borrowers_id ON borrowers(borrower_id);
            ANALYZE;
        """)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "data" / "ok_synthetic.db"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    b, l, m, c, meta = build(args.seed)
    # 평가 정답(anomaly)은 에이전트가 읽는 DB에 넣지 않고 별도 파일로 둔다.
    answer = meta.pop("anomaly_answer").iloc[0]
    Path(args.out).parent.joinpath("ANSWER_KEY_do_not_load.txt").write_text(answer, encoding="utf-8")
    write_sqlite(Path(args.out), borrowers=b, loans=l, loan_monthly=m, product_catalog=c, meta_snapshot=meta)
    print(f"wrote {args.out}: loans={len(l):,} monthly_rows={len(m):,}")


if __name__ == "__main__":
    main()
