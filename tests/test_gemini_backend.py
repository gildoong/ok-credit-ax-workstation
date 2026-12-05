"""Gemini 백엔드 루프 검증. API 키 없이 SDK의 실제 응답 타입으로 만든 가짜 응답을 흘려 넣는다."""
import json

import pytest
from google.genai import errors, types

from src.ok_agent import agent as A
from src.ok_agent.llm_gemini import ask_gemini, function_declarations, to_gemini_schema


def _resp(parts, finish="STOP"):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts),
                                    finish_reason=getattr(types.FinishReason, finish))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=5),
    )


def _call(name, args, cid="c1"):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=cid))


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def generate_content(self, model, contents, config):
        self.requests.append(list(contents))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, script):
        self.models = FakeModels(script)


def test_schema_conversion_removes_null_and_claude_keys():
    tool = next(t for t in A.TOOLS if t["name"] == "portfolio_trend")
    s = to_gemini_schema(tool["input_schema"])
    assert "additionalProperties" not in s
    assert s["properties"]["product"]["type"] == "string"
    assert None not in s["properties"]["product"]["enum"]
    assert set(s["required"]) == {"start_month", "end_month"}


def test_all_tools_convert():
    decls = function_declarations(A.TOOLS)
    assert [d.name for d in decls] == [t["name"] for t in A.TOOLS]
    empty = next(d for d in decls if d.name == "data_info")
    assert empty.parameters_json_schema is None   # 인자 없는 도구는 스키마를 보내지 않는다
    trend = next(d for d in decls if d.name == "portfolio_trend").parameters_json_schema
    assert "null" not in json.dumps(trend, ensure_ascii=False).replace("생략", "")


def test_tool_loop_runs_whitelisted_function_and_returns_text():
    client = FakeClient([
        _resp([_call("portfolio_trend", {"start_month": "2026-09", "end_month": "2026-09"})]),
        _resp([types.Part.from_text(text="2026-09 연체율은 조회 결과와 같습니다.")]),
    ])
    text, calls, meta = ask_gemini("2026년 9월 연체율", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert text.startswith("2026-09 연체율")
    assert calls[0]["name"] == "portfolio_trend" and calls[0]["error"] is False
    assert meta["usage"]["input_tokens"] == 20
    # 두 번째 요청에는 모델 턴(함수 호출)과 함수 응답이 그대로 이어 붙어 있어야 한다
    second = client.models.requests[1]
    assert second[1].role == "model" and second[1].parts[0].function_call.name == "portfolio_trend"
    fr = second[2].parts[0].function_response
    assert fr.name == "portfolio_trend" and fr.id == "c1" and "result" in fr.response


def test_unknown_tool_is_not_executed():
    client = FakeClient([
        _resp([_call("run_sql", {"q": "DELETE FROM loans"})]),
        _resp([types.Part.from_text(text="실행할 수 없습니다.")]),
    ])
    _, calls, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert calls[0]["error"] is True
    fr = client.models.requests[1][2].parts[0].function_response
    assert "허용되지 않은 도구" in json.dumps(fr.response, ensure_ascii=False)


def test_bad_arguments_return_error_to_model():
    client = FakeClient([
        _resp([_call("portfolio_trend", {"start_month": "2030-01", "end_month": "2030-02"})]),
        _resp([types.Part.from_text(text="데이터 기간 밖입니다.")]),
    ])
    _, calls, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert calls[0]["error"] is True


def test_safety_block_is_reported_as_refusal():
    client = FakeClient([_resp([types.Part.from_text(text="")], finish="SAFETY")])
    text, _, meta = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert meta.get("refused") is True and "답하지 않았습니다" in text


def test_api_error_is_handled():
    err = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    client = FakeClient([err, err, err])   # 재시도 2회까지 모두 실패
    text, _, meta = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client, sleep=lambda s: None)
    assert "429" in text and meta["error"].startswith("429")


def test_resolve_mode_prefers_available_provider(monkeypatch, tmp_path):
    monkeypatch.setattr(A.Path, "home", lambda: tmp_path)   # ~/.config/anthropic 영향 제거
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OK_LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    assert A.resolve_mode("auto") == "offline"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert A.resolve_mode("auto") == "gemini"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert A.resolve_mode("auto") == "claude"
    monkeypatch.setenv("OK_LLM_PROVIDER", "gemini")
    assert A.resolve_mode("auto") == "gemini"


def test_ask_routes_to_gemini_with_guardrails(monkeypatch):
    seen = {}

    def fake(question, system, tools, run_tool):
        seen["q"] = question
        return "답변 010-1234-5678", [], {}

    monkeypatch.setattr("src.ok_agent.llm_gemini.ask_gemini", fake)
    r = A.ask("2026년 9월 연체율", mode="gemini")
    assert r["mode"] == "gemini" and "1234-5678" not in r["answer"] and "합성 데이터" in r["answer"]
    blocked = A.ask("주민번호900101-1234567 조회", mode="gemini")
    assert blocked["refused"] and "q" in seen and "900101" not in seen["q"]


def test_parallel_calls_without_ids_answered_in_one_turn():
    client = FakeClient([
        _resp([_call("delinquency_flow", {"month": "2025-12"}, cid=None),
               _call("search_regulations", {"query": "매각 상각", "k": 2}, cid=None)]),
        _resp([types.Part.from_text(text="분기말 매각 효과입니다.")]),
    ])
    _, calls, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert [c["name"] for c in calls] == ["delinquency_flow", "search_regulations"]
    reply = client.models.requests[1][2]
    assert reply.role == "user" and len(reply.parts) == 2
    assert all(p.function_response.id is None for p in reply.parts)


def test_string_null_filter_is_ignored():
    client = FakeClient([
        _resp([_call("portfolio_trend", {"start_month": "2026-09", "end_month": "2026-09", "product": "null"})]),
        _resp([types.Part.from_text(text="ok")]),
    ])
    _, calls, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert calls[0]["error"] is False


def test_malformed_call_is_retried_once():
    client = FakeClient([
        _resp([types.Part.from_text(text="")], finish="MALFORMED_FUNCTION_CALL"),
        _resp([types.Part.from_text(text="다시 시도해 답했습니다.")]),
    ])
    text, _, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert text.startswith("다시 시도")


def test_429_is_retried_with_backoff():
    err = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    waits = []
    client = FakeClient([err, _resp([types.Part.from_text(text="성공")])])
    text, _, _ = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client, sleep=waits.append)
    assert text == "성공" and waits == [2]


def test_network_error_is_handled():
    import httpx2
    client = FakeClient([httpx2.ConnectError("down")])
    text, _, meta = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool, client=client)
    assert "연결하지 못했습니다" in text and meta["error"].startswith("network")


def test_missing_key_does_not_crash(monkeypatch):
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    text, calls, meta = ask_gemini("x", A.SYSTEM_PROMPT, A.TOOLS, A.run_tool)
    assert "키" in text and meta["error"].startswith("no_key") and calls == []
