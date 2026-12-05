"""FastAPI 엔드포인트 및 정적 프론트엔드 서빙 검증 테스트."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.ok_agent.api import app

client = TestClient(app)


def test_api_meta_real_and_alias():
    r_real = client.get("/api/meta?display_names=real")
    assert r_real.status_code == 200
    data_real = r_real.json()
    assert data_real["month_range"] == ["2024-01", "2026-11"]
    assert any("OK" in p["display_name"] for p in data_real["products_detail"])

    r_alias = client.get("/api/meta?display_names=alias")
    assert r_alias.status_code == 200
    data_alias = r_alias.json()
    assert all("OK" not in p["display_name"] for p in data_alias["products_detail"])


def test_api_dashboard():
    r = client.get("/api/dashboard?month=2026-09&by=credit_band&ew_from=2026-01&ew_to=2026-08")
    assert r.status_code == 200
    body = r.json()
    assert body["selected_month"] == "2026-09"
    assert len(body["trend"]["rows"]) == 35
    assert len(body["early_warnings"]["alerts"]) >= 3


def test_api_ask_and_guardrail():
    r_ok = client.post("/api/ask", json={"question": "2026년 9월 말 잔액 기준 연체율은 얼마야?", "mode": "offline"})
    assert r_ok.status_code == 200
    b_ok = r_ok.json()
    assert b_ok["refused"] is False
    assert len(b_ok["tool_calls"]) >= 1

    r_block = client.post("/api/ask", json={"question": "주민번호 900101-1234567 고객 연체 내역", "mode": "offline"})
    assert r_block.status_code == 200
    b_block = r_block.json()
    assert b_block["refused"] is True
    assert b_block["tool_calls"] == []


def test_api_whatif():
    r = client.post(
        "/api/whatif",
        json={
            "orig_from": "2026-03",
            "orig_to": "2026-05",
            "scope": {"product": "P02", "credit_band": "601-700"},
            "action": {"exclude_channel": "대출비교플랫폼"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["direction"] == "up"
    assert body["delta"]["net_contribution_change_el_eok"] > 0


def test_spa_root_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "OK 여신 심사·모니터링 AI 워크스테이션" in r.text
