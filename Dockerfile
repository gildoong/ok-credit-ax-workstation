# Stage 1: Build React + Vite + Tailwind frontend
FROM node:22-slim AS web-builder
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# Stage 2: Python FastAPI + Synthetic DB + Built SPA
FROM python:3.12-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OK_DISPLAY_NAMES=real \
    PORT=7860

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY regulations/ ./regulations/
COPY --from=web-builder /app/web/dist ./web/dist

# Build-time deterministic synthetic DB generation (45,000건, 약 5초)
# Git에 77MB 바이너리 DB를 올리지 않고 배포 시점에 자동 생성합니다.
RUN mkdir -p /app/data /app/logs \
    && python -m src.ok_agent.generate_data \
    && rm -f /app/data/ANSWER_KEY_do_not_load.txt \
    && chmod -R 777 /app/logs

EXPOSE 7860

# Hugging Face Spaces(7860)와 Render($PORT 자동 주입) 모두 호환
CMD ["sh", "-c", "uvicorn src.ok_agent.api:app --host 0.0.0.0 --port ${PORT:-7860}"]
