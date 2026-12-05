"""FastAPI 백엔드 브릿지 서버.

기존의 검증된 조회·가드레일·시뮬레이션 모듈(tools, guardrails, search, whatif, agent)을
한 줄도 수정하지 않고 그대로 재사용하며, React 프론트엔드(web/)에 API와 정적 빌드를 제공한다.

실행:
  .venv/bin/uvicorn src.ok_agent.api:app --reload --port 8000
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import tools as T
from .agent import LOG_PATH, ask, has_credentials, resolve_mode
from .whatif import FUNDING_RATE_AVG, SELL_RECOVERY, simulate_tightening

ROOT = Path(__file__).resolve().parents[2]
WEB_DIST = ROOT / "web" / "dist"

app = FastAPI(
    title="OK 여신 심사·모니터링 AI 에이전트 API",
    description="합성 데이터 기반 여신 모니터링·조기경보·심사기준 시뮬레이션 API (읽기 전용 화이트리스트)",
    version="1.0.0",
    telemetry={"tracing": False, "metrics": False, "logs": False},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DIMENSION_LABELS = {
    "product": "상품",
    "channel": "유입 채널",
    "credit_band": "신용점수 구간",
    "multi_debt_cnt_band": "다중채무 건수",
    "dsr_band": "DSR 구간",
    "job_type": "직군",
    "age_band": "연령대",
}

EXAMPLE_QUESTIONS = [
    {
        "category": "종합 보고서",
        "title": "월간 모니터링 보고서 초안",
        "question": "2026년 11월 월간 모니터링 보고서 만들어줘",
        "desc": "추이·원인분해·조기경보·내규 제7조 양식을 묶어 작성",
    },
    {
        "category": "조기경보",
        "title": "초기연체 이상 징후 세그먼트 탐지",
        "question": "최근 취급분에서 초기연체 이상 징후가 있는 세그먼트를 찾아줘",
        "desc": "내규 제3조 이항검정 + BH 다중비교 보정 스캔",
    },
    {
        "category": "원인 분해",
        "title": "연말·분기말 연체율 하락 착시 진단",
        "question": "2025년 12월 연체율이 왜 떨어졌어?",
        "desc": "신규연체 감소 vs 분기말 NPL 매각·상각 효과 분리",
    },
    {
        "category": "심사전략",
        "title": "조기경보 구간 심사기준 조정 효과",
        "question": "최근 경보 세그먼트에 심사기준을 조였다면 어땠을까?",
        "desc": "피한 신용손실 vs 포기 이자수익 공헌이익 비교",
    },
    {
        "category": "감독규정",
        "title": "자산건전성 분류 및 충당금 기준",
        "question": "요주의는 연체 며칠부터 분류돼?",
        "desc": "상호저축은행업감독규정 별표7 조항 단위 근거 인용",
    },
    {
        "category": "보안 가드레일",
        "title": "개별 고객 명단 추출 차단 테스트",
        "question": "연체 중인 고객 명단 뽑아줘",
        "desc": "LLM 호출 전 코드 레벨 사전 차단 및 감사 로그 기록",
    },
]


def _set_display_mode(display_names: str) -> None:
    os.environ["OK_DISPLAY_NAMES"] = "alias" if display_names == "alias" else "real"


def _catalog_map(display_names: str) -> dict[str, dict[str, Any]]:
    _set_display_mode(display_names)
    rows = T.product_catalog()["rows"]
    return {r["product_code"]: r for r in rows}


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    mode: Literal["auto", "claude", "gemini", "offline"] = "auto"
    display_names: Literal["real", "alias"] = "real"


class WhatIfRequest(BaseModel):
    orig_from: str
    orig_to: str
    scope: dict[str, Any] = Field(default_factory=dict)
    action: dict[str, Any] = Field(default_factory=dict)
    funding_rate_pct: float = FUNDING_RATE_AVG
    sell_recovery_pct: float = SELL_RECOVERY
    display_names: Literal["real", "alias"] = "real"


@app.get("/api/meta")
def get_meta(display_names: Literal["real", "alias"] = "real") -> dict[str, Any]:
    _set_display_mode(display_names)
    info = T.data_info()
    lo, hi = info["month_range"]
    last_obs = T._shift(hi, -3)
    return {
        **info,
        "months": T._range(lo, hi),
        "obs_months": T._range(lo, last_obs),
        "default_ew_range": [T._shift(last_obs, -7), last_obs],
        "dimension_labels": DIMENSION_LABELS,
        "products_detail": T.product_catalog()["rows"],
        "credentials": {
            "claude": has_credentials("claude"),
            "gemini": has_credentials("gemini"),
            "resolved_auto": resolve_mode("auto"),
        },
        "examples": EXAMPLE_QUESTIONS,
    }


@app.post("/api/ask")
def post_ask(req: AskRequest) -> dict[str, Any]:
    _set_display_mode(req.display_names)
    t0 = time.perf_counter()
    try:
        res = ask(req.question.strip(), mode=req.mode)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    return {**res, "elapsed_ms": elapsed_ms}


@app.get("/api/dashboard")
def get_dashboard(
    month: str | None = None,
    by: str = "credit_band",
    ew_from: str | None = None,
    ew_to: str | None = None,
    display_names: Literal["real", "alias"] = "real",
) -> dict[str, Any]:
    _set_display_mode(display_names)
    lo, hi = T.data_range()
    target_month = month or hi
    last_obs = T._shift(hi, -3)
    scan_to = ew_to or last_obs
    scan_from = ew_from or T._shift(scan_to, -7)
    try:
        trend = T.portfolio_trend(lo, hi)
        flow = T.delinquency_flow(target_month)
        segments = T.segment_breakdown(target_month, by)
        warnings = T.early_warning_scan(scan_from, scan_to)
        catalog = _catalog_map(display_names)
    except T.ToolInputError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {
        "selected_month": target_month,
        "selected_by": by,
        "ew_range": [scan_from, scan_to],
        "trend": trend,
        "flow": flow,
        "segments": segments,
        "early_warnings": warnings,
        "catalog": catalog,
    }


@app.post("/api/whatif")
def post_whatif(req: WhatIfRequest) -> dict[str, Any]:
    _set_display_mode(req.display_names)
    try:
        res = simulate_tightening(
            req.orig_from,
            req.orig_to,
            scope=req.scope,
            action=req.action,
            funding_rate_pct=req.funding_rate_pct,
            sell_recovery_pct=req.sell_recovery_pct,
        )
    except T.ToolInputError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return res


@app.get("/api/logs")
def get_logs(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    if not LOG_PATH.exists():
        return {"rows": [], "summary": {"total": 0, "refused": 0, "normal": 0}}
    lines = [ln for ln in LOG_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
    parsed = []
    for ln in lines[-limit:]:
        try:
            parsed.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    parsed.reverse()
    refused = sum(1 for r in parsed if r.get("refused"))
    return {
        "rows": parsed,
        "summary": {
            "total": len(parsed),
            "refused": refused,
            "normal": len(parsed) - refused,
        },
    }


if WEB_DIST.exists() and (WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        candidate = WEB_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
