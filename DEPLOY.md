# 라이브 데모 무료 배포 가이드 (5분 완성)

이 프로젝트는 **단일 `Dockerfile`**로 React 프론트엔드 빌드 + 합성 DB(45,000건) 생성 + FastAPI 서버 실행까지 자동화되어 있습니다.  
**77MB DB 파일은 Git에 올릴 필요가 없으며**, 배포 서버가 빌드 시 5초 만에 동일한 시드(`20261205`)로 자동 생성합니다.

---

## 방법 1. Hugging Face Spaces (가장 추천 — 완전 무료 · 카드 등록 불필요 · 16GB RAM)

1. [huggingface.co/new-space](https://huggingface.co/new-space) 접속 후 로그인
2. Space 설정 입력:
   - **Space name:** `ok-credit-ax-workstation` (원하는 영문명)
   - **SDK:** **`Docker`** → 템플릿 **`Blank`** 선택
   - **Hardware:** `CPU basic (Free)`
   - **Visibility:** `Public`
3. 로컬 프로젝트에서 파일 업로드 (또는 `git push`):
   - 필수 업로드 항목: `Dockerfile`, `requirements.txt`, `src/`, `regulations/`, `web/` (단, `web/node_modules` 제외!)
   - **중요:** Hugging Face Spaces는 `README.md` 맨 위에 아래 YAML 헤더가 있으면 Docker 앱으로 인식합니다(이미 빈 Space 생성 시 자동 생성되므로, `README.md`는 Space 기본 헤더를 유지하세요):
     ```yaml
     ---
     title: OK Credit Risk AX Workstation
     emoji: 🟠
     colorFrom: yellow
     colorTo: red
     sdk: docker
     app_port: 7860
     ---
     ```
4. 약 2~3분 빌드 완료 후 **`https://huggingface.co/spaces/<본인아이디>/ok-credit-ax-workstation`** (직접 앱 주소: **`https://<본인아이디>-ok-credit-ax-workstation.hf.space`**)로 즉시 접속됩니다!
5. *(선택 — 실시간 LLM 모드 켜기)* Space 상단 **Settings → Variables and secrets → New secret**에 `GEMINI_API_KEY` (또는 `ANTHROPIC_API_KEY`)를 등록하면, 방문자가 실제 LLM 에이전트 모드까지 바로 체험할 수 있습니다. (키를 안 넣어도 `offline` 검증 모드로 100% 정상 동작합니다.)

---

## 방법 2. Render (GitHub 저장소 연동 1클릭)

1. 이 폴더를 본인 GitHub 저장소에 푸시합니다(`.gitignore`가 77MB DB와 `.venv`, `node_modules`를 자동 제외하므로 가볍게 푸시됩니다).
2. [dashboard.render.com](https://dashboard.render.com) → **New + → Blueprint** (또는 **Web Service**) 선택 후 방금 올린 GitHub 저장소 연결.
3. `render.yaml`이 자동 인식되어 **Free 플랜 Docker 배포**가 시작됩니다.
4. 완료 후 발급되는 `https://ok-credit-ax-workstation.onrender.com` 주소를 노션 포트폴리오 버튼에 연결합니다.
   - *(팁: Render 무료 플랜은 15분 미사용 시 절전되므로, [uptimerobot.com](https://uptimerobot.com) 무료 모니터로 `/api/meta`에 5분마다 핑을 걸어두면 면접관이 열 때 1초 만에 뜹니다.)*
