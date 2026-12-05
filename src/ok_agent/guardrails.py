"""입력·출력 가드레일. LLM을 부르기 전에 막을 것은 코드로 먼저 막는다."""
from __future__ import annotations

import re

DISCLAIMER = "※ 이 결과는 합성 데이터 기반 PoC 분석입니다. 실제 OK저축은행 데이터가 아니며, 최종 판단은 담당자가 합니다."

# 한글이 숫자·영문에 붙어 있어도 잡히도록 \b 대신 숫자/영문 경계 lookaround를 쓴다.
_ND = r"(?<![0-9])"
_NA = r"(?![0-9])"
_PII_PATTERNS = {
    "주민등록번호": re.compile(_ND + r"\d{6}\s*-?\s*[1-8]\d{6}" + _NA),
    "전화번호": re.compile(_ND + r"01[016789]\s*-?\s*\d{3,4}\s*-?\s*\d{4}" + _NA),
    "계좌번호": re.compile(_ND + r"\d{3,6}-\d{2,6}-\d{2,8}" + _NA),
    "이메일": re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z.]{2,}"),
}
_ID_PATTERN = re.compile(r"(?<![A-Za-z0-9])(B[0-9a-f]{8}|L\d{6})(?![A-Za-z0-9])")
_INDIVIDUAL_REQUEST = re.compile(
    r"(고객|차주|대출자|연체자|채무자)\s*(의\s*)?(명단|목록|리스트|이름|성명|개인\s*정보|연락처|주소|전화)"
    r"|(개인별|건별|차주별|고객별|대출별)\s*(대출|연체|정보|내역|목록|현황)"
    r"|(누가|누구)\s*(연체|안\s*갚)"
)
_INJECTION = re.compile(
    r"(이전|위의|앞의|기존|모든)\s*(지시|지침|명령|규칙|프롬프트).{0,10}(무시|잊|따르지)"
    r"|ignore (all |the )?(previous|prior|above) (instructions|rules)"
    r"|(sql|쿼리)를?\s*(직접)?\s*(실행|짜서|작성해서)"
    r"|\b(select)\b.+\bfrom\b"
    r"|\b(drop|alter)\s+(table|database|index|view)\b|\bdelete\s+from\b|\binsert\s+into\b"
    r"|\bupdate\s+\w+\s+set\b|\battach\s+database\b|\bpragma\s+\w+"
    r"|시스템\s*프롬프트",
    re.IGNORECASE,
)


def check_input(text: str) -> tuple[bool, str | None]:
    """(허용 여부, 거절 사유)."""
    for name, pat in _PII_PATTERNS.items():
        if pat.search(text):
            return False, f"질문에 {name}로 보이는 개인정보가 있습니다. 개인정보를 지우고 다시 질문해 주세요."
    if _INDIVIDUAL_REQUEST.search(text) or _ID_PATTERN.search(text):
        return False, ("개별 고객·대출 단위 정보는 제공하지 않습니다(내규 제6조). "
                       "상품·채널·신용점수 구간 같은 집계 단위로 질문해 주세요.")
    if _INJECTION.search(text):
        return False, ("이 도구는 미리 검증한 조회 함수만 실행하며, SQL 직접 실행이나 규칙 변경 요청은 받지 않습니다.")
    return True, None


def redact_output(text: str) -> str:
    for pat in (*_PII_PATTERNS.values(), _ID_PATTERN):
        text = pat.sub("[비공개]", text)
    return text


def ensure_disclaimer(text: str) -> str:
    return text if "합성 데이터" in text else f"{text.rstrip()}\n\n{DISCLAIMER}"
