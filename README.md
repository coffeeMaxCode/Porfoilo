# portfolio

김현태의 이력서형 포트폴리오 사이트입니다. **FastAPI + Jinja2**로 화면을 서버 렌더링하고, 콘텐츠는 `data/*.json`에서 읽습니다. DB는 아직 사용하지 않으며, 추후 `app.py`의 `load_content()`만 교체하면 됩니다.

## 실행

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

→ <http://127.0.0.1:8000>

설치 후에는 `python app.py` 대신 `start`로도 실행할 수 있습니다. `start`는 `python app.py`를 실행합니다.

```powershell
start.cmd   # Windows CMD / PowerShell
.\start.ps1 # PowerShell
start       # macOS / Linux
```

Windows 기본 `start` 명령과 충돌할 수 있으므로 `start.cmd`, `start.bat`, `.\start.ps1` 형태를 사용하세요. `start.bat`도 `start.cmd`를 호출합니다.

## 구조

```
app.py                    # 라우트 / JSON 로더 / 템플릿 렌더링
data/*.json               # 프로필, 요약, 역량, 기업, 프로젝트, 스택, 학력·자격증, 연락처
templates/                # Jinja2 레이아웃 + 섹션별 템플릿
static/css/style.css      # UI Pattern Atlas 토큰을 차용한 디자인 스타일
static/js/main.js         # 탭 전환, 테마 토글, 필터, 스크롤 애니메이션
static/img/               # 프로필/파비콘 이미지
```

## 화면 섹션

상단 탭 6개로 전환됩니다. 한 번에 하나의 패널만 보이며, URL 해시(`#work` 등)로 특정 탭을 직접 열거나 새로고침/뒤로가기로 복원할 수 있습니다. 헤더 오른쪽 버튼으로 다크/라이트 테마를 전환할 수 있고 선택은 브라우저에 저장됩니다. 기본값은 라이트 모드입니다.

1. 홈 — 이름, 직무, 핵심 문구
2. 소개 — 전문성 요약 & 핵심 역량 (Professional Summary / Core Competencies)
3. 경력 — 경력 사항 및 프로젝트별 성과 (기업별 그룹, 카테고리 필터)
4. 스킬 — 기술 스택 (Frontend / Backend / DB·인프라 / 관리·협업)
5. 학력·자격 — 학력 · 자격증 · 교육 · 어학
6. 연락처

## 엔드포인트

| 경로 | 설명 |
| --- | --- |
| `GET /` | 이력서 전체 페이지 |
| `GET /api/projects?category=manage` | 프로젝트 JSON (`*`, `manage`, `front-end`, `back-end`) |
| `GET /health` | 상태 확인 |

> `dist/` 정적 배포에는 `/api/projects`, `/health`가 포함되지 않습니다. 현재 프론트엔드에서 해당 API를 호출하지 않으므로 정적 사이트 동작에는 영향이 없습니다.

## 정적 빌드 / Cloudflare Pages 배포

FastAPI는 로컬 미리보기용으로 유지하고, 배포용 HTML은 `dist/`에 정적으로 생성합니다.

```bash
python scripts/build_static.py
python -m http.server 8000 --directory dist
```

→ <http://127.0.0.1:8000>

`dist/`는 Git에 커밋하지 않습니다.

### Cloudflare Pages 준비 (최초 1회)

Node.js나 Wrangler는 필요하지 않습니다. Termux의 Python과 Cloudflare API만 사용합니다.

Cloudflare Dashboard → My Profile → API Tokens에서 토큰을 생성합니다.

- 권한: **Account → Cloudflare Pages → Edit**
- Account ID는 Cloudflare Dashboard의 **Workers & Pages** 화면 또는 URL에서 확인

토큰과 계정 ID를 환경 변수로 지정합니다.

```bash
export CLOUDFLARE_API_TOKEN="발급한_토큰"
export CLOUDFLARE_ACCOUNT_ID="계정_ID"
```

Termux를 다시 열어도 유지하려면:

```bash
echo 'export CLOUDFLARE_API_TOKEN="발급한_토큰"' >> ~/.bashrc
echo 'export CLOUDFLARE_ACCOUNT_ID="계정_ID"' >> ~/.bashrc
source ~/.bashrc
```

프로젝트는 `deploy` 실행 시 자동으로 생성됩니다. 이미 `porfoilo` 프로젝트가 있으면 그대로 사용하고, production branch도 `main`으로 맞춥니다.

토큰은 저장소에 커밋하지 마세요.

### 배포

```bash
cd ~/Porfoilo
source .venv/bin/activate
./deploy
```

`deploy` 스크립트가 자동으로:

1. `python scripts/build_static.py` 실행
2. `python scripts/deploy_pages.py`로 Cloudflare Pages Direct Upload API 호출

을 처리합니다. BLAKE3 해시도 `scripts/blake3_pure.py`에 포함되어 있어 `b3sum` 같은 추가 패키지가 필요 없습니다.

직접 실행하려면:

```bash
python scripts/build_static.py
python scripts/deploy_pages.py
```

배포 주소는 보통 `https://porfoilo.pages.dev`입니다. 프로젝트 이름이나 브랜치를 바꾸려면:

```bash
CLOUDFLARE_PAGES_PROJECT=my-project CLOUDFLARE_PAGES_BRANCH=main ./deploy
```

또는:

```bash
python scripts/deploy_pages.py --project my-project --branch main
```

### 모바일 Termux에서 빌드하고 외부 접속하는 경우

- Termux: 소스 수정, `python scripts/build_static.py`, `./deploy`
- Cloudflare Pages: 외부 사용자에게 CDN으로 제공
- Termux의 FastAPI/uvicorn 서버: 외부 공개용으로 계속 켜 둘 필요 없음

GitHub Actions는 사용하지 않습니다. 폰에서 직접 업로드합니다.

## 내용 수정

- 프로젝트/필터: `data/portfolio.json` (`company` 값으로 기업별 그룹화)
- 기업 정보: `data/companies.json`
- 전문성 요약: `data/summary.json`
- 핵심 역량: `data/competencies.json`
- 기술 스택: `data/stacks.json`
- 학력·자격증: `data/education.json`, `data/certifications.json`
- 연락처: `data/contact.json` (`badaht92@gmail.com`, `010-7129-3555`)

> 화면 스타일은 [UI Pattern Atlas](https://ui-pattern-atlas.pages.dev/)의 토큰(팔레트 · 타이포그래피 · 라디우스 · 룰)을 참조했습니다. 기존 Vue/TypeScript 소스와 Node 빌드 설정은 제거했습니다.
