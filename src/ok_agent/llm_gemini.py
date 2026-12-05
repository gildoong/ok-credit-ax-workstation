"""Google Gemini 백엔드 (google-genai SDK).

Claude 백엔드와 같은 시스템 프롬프트, 같은 도구 목록, 같은 run_tool(검증된 함수 화이트리스트)을 쓴다.
SDK의 자동 함수 호출은 끄고 루프를 직접 돌려, 모든 도구 호출이 run_tool과 감사 로그를 거치게 한다.

인증: GEMINI_API_KEY 또는 GOOGLE_API_KEY 환경변수(SDK가 직접 읽음).
모델: OK_GEMINI_MODEL (기본 gemini-3.8-flash, 호출 시점에 읽음). 404가 나면 환경변수로 바꾼다.
"""
from __future__ import annotations

import copy
import json
import os
import time
from typing import Any, Callable

DEFAULT_MODEL = "gemini-3.8-flash"
MAX_TURNS = 12
MAX_RETRIES_429 = 2
_BLOCKED = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "MODEL_ARMOR"}
_BAD_TOOL_CALL = {"MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL"}


def current_model() -> str:
    """환경변수를 호출 시점에 읽는다(import 후에 바꿔도 반영)."""
    return os.environ.get("OK_GEMINI_MODEL", DEFAULT_MODEL)


def _network_errors() -> tuple[type[BaseException], ...]:
    """SDK는 설치 환경에 따라 httpx 또는 httpx2를 쓴다. 있는 쪽의 HTTP 오류를 모두 잡는다."""
    errs: list[type[BaseException]] = [ConnectionError, TimeoutError]
    for mod in ("httpx", "httpx2"):
        try:
            errs.append(__import__(mod).HTTPError)
        except (ImportError, AttributeError):
            pass
    return tuple(errs)


def has_gemini_credentials() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))


def to_gemini_schema(schema: dict) -> dict | None:
    """Claude용 JSON Schema를 Gemini가 받는 형태로 바꾼다(중첩 object까지 재귀).

    - type: ["string", "null"] 같은 nullable 표기를 단일 타입으로 바꾸고, 해당 필드를 선택(optional)으로 돌린다.
    - enum 안의 None을 뺀다.
    - additionalProperties, strict 같은 Claude 전용 키는 지운다.
    - 설명의 "없으면 null"은 "없으면 이 인자를 생략"으로 바꾼다(필드를 선택으로 돌렸으므로).
    - 인자가 없는 도구는 None을 돌려준다(빈 properties를 보내지 않는다).
    """
    s = copy.deepcopy(schema)
    if not s.get("properties"):
        return None
    return _convert_object(s)


def _convert_object(s: dict) -> dict:
    s.pop("additionalProperties", None)
    required = list(s.get("required", []))
    for name, prop in s.get("properties", {}).items():
        t = prop.get("type")
        if isinstance(t, list):
            non_null = [x for x in t if x != "null"]
            prop["type"] = non_null[0] if non_null else "string"
            if "null" in t and name in required:
                required.remove(name)
        if "enum" in prop:
            prop["enum"] = [v for v in prop["enum"] if v is not None]
        if isinstance(prop.get("description"), str):
            prop["description"] = prop["description"].replace("없으면 null", "없으면 이 인자를 생략")
        if prop.get("type") == "object" and prop.get("properties"):
            _convert_object(prop)
        if prop.get("type") == "array" and isinstance(prop.get("items"), dict):
            prop["items"].pop("additionalProperties", None)
    # Gemini에서는 boolean·number 인자도 생략할 수 있게 둔다(함수 쪽 기본값 사용)
    s["required"] = [r for r in required
                     if s["properties"].get(r, {}).get("type") not in ("boolean", "number")]
    return s


def function_declarations(tools: list[dict]) -> list:
    from google.genai import types

    out = []
    for t in tools:
        schema = to_gemini_schema(t["input_schema"])
        kw = {"parameters_json_schema": schema} if schema is not None else {}
        out.append(types.FunctionDeclaration(name=t["name"], description=t["description"], **kw))
    return out


def ask_gemini(question: str, system_prompt: str, tools: list[dict],
               run_tool: Callable[[str, dict[str, Any]], tuple[str, bool]],
               client=None, model: str | None = None, sleep: Callable[[float], None] = time.sleep,
               ) -> tuple[str, list[dict], dict]:
    """(답변, 도구 호출 기록, 메타). client·sleep은 테스트에서 바꿔 끼운다."""
    from google.genai import errors, types

    if client is None:
        from google import genai
        try:
            client = genai.Client()
        except ValueError as e:   # 키가 없을 때
            return "Gemini API 키가 설정되지 않았습니다(GEMINI_API_KEY).", [], dict(error=f"no_key: {e}")
    model = model or current_model()
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        tools=[types.Tool(function_declarations=function_declarations(tools))],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    contents: list = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]
    calls: list[dict] = []
    usage = dict(input_tokens=0, output_tokens=0, thinking_tokens=0)
    bad_call_retry = 0
    for _ in range(MAX_TURNS):
        resp = None
        for attempt in range(MAX_RETRIES_429 + 1):
            try:
                resp = client.models.generate_content(model=model, contents=contents, config=config)
                break
            except errors.ClientError as e:
                code = getattr(e, "code", None)
                if code == 429 and attempt < MAX_RETRIES_429:
                    sleep(2 ** (attempt + 1))   # 2초, 4초 후 재시도
                    continue
                msg = {429: "요청 한도를 넘었습니다. 잠시 후 다시 시도해 주세요",
                       404: f"모델 {model}을 쓸 수 없습니다. OK_GEMINI_MODEL을 확인하세요"}.get(code, "API 요청이 거부됐습니다")
                return f"{msg}({code}).", calls, dict(error=f"{code}: {str(e)[:500]}", usage=usage, model=model)
            except errors.APIError as e:
                return f"API 오류로 답하지 못했습니다({getattr(e, 'code', '?')}).", calls, \
                    dict(error=str(e)[:500], usage=usage)
            except _network_errors() as e:   # 연결 실패·타임아웃은 SDK가 감싸지 않고 그대로 올린다
                return "Gemini API에 연결하지 못했습니다.", calls, dict(error=f"network: {e}"[:500], usage=usage)
        um = getattr(resp, "usage_metadata", None)
        if um is not None:
            usage["input_tokens"] += um.prompt_token_count or 0
            usage["output_tokens"] += um.candidates_token_count or 0
            usage["thinking_tokens"] += getattr(um, "thoughts_token_count", 0) or 0

        if not resp.candidates:
            fb = getattr(resp, "prompt_feedback", None)
            return "모델이 이 요청에 답하지 않았습니다.", calls, \
                dict(refused=True, usage=usage, block=str(getattr(fb, "block_reason", None)))
        cand = resp.candidates[0]
        reason = getattr(cand.finish_reason, "name", str(cand.finish_reason))
        if reason in _BLOCKED:
            return "모델이 이 요청에 답하지 않았습니다.", calls, dict(refused=True, usage=usage, finish=reason)
        if reason in _BAD_TOOL_CALL and not (resp.function_calls or []):
            if bad_call_retry < 1:   # 형식이 깨진 도구 호출은 같은 요청으로 한 번만 다시 시도한다
                bad_call_retry += 1
                continue
            return "도구 호출 형식 오류가 반복돼 답하지 못했습니다.", calls, dict(usage=usage, finish=reason)
        # 사고 서명(thought signature)이 담긴 원래 content를 그대로 되돌려 보내야 다음 턴이 깨지지 않는다.
        if cand.content is not None:
            contents.append(cand.content)
        fcs = resp.function_calls or []
        if not fcs:
            text = (resp.text or "").strip()
            if reason == "MAX_TOKENS":
                text += "\n\n(답변이 길이 제한으로 잘렸습니다.)"
            return text or "답변을 만들지 못했습니다.", calls, dict(usage=usage, model=model, finish=reason)
        parts = []
        for fc in fcs:
            args = dict(fc.args or {})
            t0 = time.perf_counter()
            out, is_err = run_tool(fc.name, args)
            calls.append(dict(name=fc.name, input=args, error=is_err,
                              ms=round(1000 * (time.perf_counter() - t0))))
            payload = json.loads(out)
            response = {"error": payload["error"]} if is_err and isinstance(payload, dict) and "error" in payload \
                else {"result": payload}
            parts.append(types.Part.from_function_response(name=fc.name, response=response, id=fc.id))
        contents.append(types.Content(role="user", parts=parts))
    return "도구 호출 한도에 도달해 답을 마치지 못했습니다.", calls, dict(usage=usage, error="max_turns")
