"""규정 문서 검색 (조항 단위 BM25).

regulations/*.md 를 '## 제n조' 단위로 나눠 색인한다. 한국어 형태소 분석기 없이
어절 + 글자 2-gram 토큰을 써서 표현이 조금 달라도 찾을 수 있게 했다.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[2]
REG_DIR = ROOT / "regulations"


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[0-9A-Za-z가-힣%~.+-]+", text.lower())
    grams = [w[i:i + 2] for w in words if len(w) > 1 for i in range(len(w) - 1)]
    return words + grams


@lru_cache(maxsize=1)
def _index():
    chunks = []
    for path in sorted(REG_DIR.glob("*.md")):
        doc = path.stem
        title = ""
        parts = re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))
        head = parts[0]
        m = re.search(r"(?m)^# (.+)$", head)
        title = m.group(1).strip() if m else doc
        for part in parts[1:]:
            header, _, body = part.partition("\n")
            art = re.match(r"(제\d+조)", header)
            chunks.append(dict(doc=doc, title=title, article=art.group(1) if art else header.strip(),
                               heading=header.strip(), text=body.strip(),
                               source=f"{doc} {art.group(1) if art else header.strip()}"))
    bm25 = BM25Okapi([_tokens(c["heading"] + " " + c["text"]) for c in chunks])
    return chunks, bm25


def search_regulations(query: str, k: int = 3) -> dict:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query가 비어 있습니다.")
    k = max(1, min(int(k), 5))
    chunks, bm25 = _index()
    scores = bm25.get_scores(_tokens(query))
    order = sorted(range(len(chunks)), key=lambda i: -scores[i])[:k]
    hits = [dict(source=chunks[i]["source"], heading=chunks[i]["heading"], score=round(float(scores[i]), 2),
                 text=chunks[i]["text"]) for i in order if scores[i] > 0]
    return dict(query=query, hits=hits,
                note="[공개]는 공개 자료 요약, [가정]은 PoC용 가상 기준. 인용 시 source를 그대로 표기.")
