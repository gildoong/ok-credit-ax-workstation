#!/usr/bin/env zsh
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d "web/dist" ]; then
  echo "[1/2] React 프론트엔드 빌드 중..."
  (cd web && npm run build)
fi

echo "[2/2] OK 여신 리스크 AX 워크스테이션 실행: http://127.0.0.1:8000"
exec .venv/bin/python -m uvicorn src.ok_agent.api:app --host 127.0.0.1 --port 8000
