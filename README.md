# portfolio

김현태의 이력서형 포트폴리오 사이트입니다. `data/*.json`과 `templates/`(Jinja2)를 정적 HTML(`dist/`)로 빌드해 서빙합니다. 운영 서버는 Python 앱 없이 정적 파일만 서빙하므로 로컬 미리보기·자체 서버·Cloudflare Pages 모두 동일한 결과물을 사용합니다.

## 실행 (로컬 미리보기)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux / Termux
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

→ <http://127.0.0.1:8000>

`python app.py`는 시작 시 `dist/`를 새로 빌드한 뒤 `http://127.0.0.1:8000`에서 정적 파일만 서빙합니다(표준 라이브러리만 사용, 종료는 `Ctrl+C`).

설치 후에는 `python app.py` 대신 `start` 스크립트로도 실행할 수 있습니다. 모두 같은 `python app.py`를 호출합니다.

```powershell
start.cmd   # Windows CMD
start.bat   # Windows 배치
.\start.ps1 # Windows PowerShell
./start     # macOS / Linux / Termux
```

Windows 기본 `start` 명령과 충돌할 수 있으므로 `start.cmd` 형태를 권장합니다.

## 구조

```
app.py                     # 로컬 미리보기 서버 (dist/ 빌드 후 정적 서빙)
scripts/build_static.py    # data/*.json 로드 + Jinja2 렌더링 → dist/ 생성
data/*.json                # 프로필, 탐색 탭, 요약, 역량, 기업, 프로젝트, 스택, 학력·자격증, 연락처
templates/                 # Jinja2 레이아웃 + 섹션별 템플릿
static/css/style.css       # 디자인 스타일 (UI Pattern Atlas 토큰 참조)
static/js/main.js          # 탭 전환, 테마 토글, 프로젝트 필터, 스크롤 애니메이션
static/img/                # 프로필/파비콘 이미지
dist/                      # 빌드 산출물 (gitignore 대상, 모든 배포 환경 공통 서빙 대상)
```

## 화면 섹션

상단 탭 6개로 전환됩니다. 한 번에 하나의 패널만 보이며, URL 해시(`#work` 등)로 특정 탭을 직접 열거나 새로고침/뒤로가기로 복원할 수 있습니다. 헤더 오른쪽 버튼으로 다크/라이트 테마를 전환할 수 있고 선택은 브라우저에 저장됩니다. 기본값은 라이트 모드입니다.

1. 홈 — 이름, 직무, 핵심 문구
2. 소개 — 전문성 요약 & 핵심 역량 (Professional Summary / Core Competencies)
3. 경력 — 경력 사항 및 프로젝트별 성과 (기업별 그룹, 카테고리 필터)
4. 스킬 — 기술 스택 (Frontend / Backend / DB·인프라 / 관리·협업)
5. 학력·자격 — 학력 · 자격증 · 교육 · 어학
6. 연락처

## 정적 빌드

```bash
python scripts/build_static.py
```

- `dist/index.html`: 탭·프로젝트 등 모든 데이터가 이미 렌더링된 HTML
- `dist/static/`: `static/` 복사본
- `dist/_headers`: Cloudflare Pages용 캐시/보안 헤더 (다른 정적 서버에서는 무시됨)

빌드만 한 뒤 다른 정적 서버로 띄워볼 수도 있습니다.

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

→ <http://127.0.0.1:8000>

`dist/`는 Git에 커밋하지 않습니다. 서버에서 배포할 때는 `git pull` 후 `python scripts/build_static.py`를 실행해 다시 생성합니다.

## 자체 서버 배포 (포트 18080 / Caddy)

외부 주소 `http://180.70.69.112:18080/`은 공유기 포트포워딩을 거쳐 Termux 기기의 Caddy로 들어옵니다. **별도의 파이썬 렌더링 서버를 두지 말고 Caddy가 `dist/`를 직접 서빙하는 방식**을 권장합니다. (예전에 `templates/`를 직접 렌더링하던 커스텀 파이썬 서버는 `nav_items` 등 변수명 불일치로 탭이 비는 문제가 있어 제거 대상입니다.)

### 방법 A (권장): Caddy가 `dist/` 직접 서빙 — 파이썬 서버 프로세스 불필요

1. Termux에서 코드를 받고 빌드합니다.

   ```bash
   cd ~/Porfoilo
   git pull
   # .venv를 쓰는 경우: source .venv/bin/activate
   python scripts/build_static.py
   ```

2. 기존에 `~/Porfoilo`를 서빙하던 커스텀 파이썬 서버 프로세스를 종료하고 자동 실행 항목도 제거합니다.

   ```bash
   ps -ef | grep python        # 포트폴리오용 서버 PID 확인 후 kill <PID>
   ls ~/.termux/boot/ 2>/dev/null  # 해당 서버를 자동 시작하는 스크립트가 있으면 내용 수정/삭제
   ```

3. Caddy 설정 파일(`ps -ef | grep caddy`로 `--config` 경로 확인, 보통 `~/Caddyfile`)에서 `18080` 사이트 블록의 `reverse_proxy ...`를 아래처럼 바꿉니다. 경로는 실제 `Porfoilo` 위치에 맞춥니다.

   ```caddyfile
   :18080 {
       root * /data/data/com.termux/files/home/Porfoilo/dist
       file_server
       encode gzip
   }
   ```

4. Caddy를 리로드합니다.

   ```bash
   caddy reload --config ~/Caddyfile
   ```

### 방법 B: Caddy `reverse_proxy` 유지 + 파이썬 정적 서버

Caddy 설정을 최소한만 바꾸고 싶다면 기존 커스텀 서버를 끄고 정적 서버만 띄웁니다.

```bash
cd ~/Porfoilo
python scripts/build_static.py
python -m http.server 8000 --bind 127.0.0.1 --directory ~/Porfoilo/dist
```

Caddy의 해당 사이트 블록에서 `reverse_proxy 127.0.0.1:<기존 파이썬 포트>`를 `reverse_proxy 127.0.0.1:8000`으로 맞춘 뒤 Caddy를 리로드합니다. 방법 A와 달리 이 파이썬 프로세스를 계속 켜 두어야 합니다.

## Cloudflare Pages 배포

정적 배포용 HTML은 로컬 자체 서버와 동일하게 `dist/`를 사용합니다.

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

배포 주소는 보통 `https://porfoilo.pages.dev`입니다. 프로젝트 이름이나 브랜치를 바꾸려면:

```bash
CLOUDFLARE_PAGES_PROJECT=my-project CLOUDFLARE_PAGES_BRANCH=main ./deploy
```

또는:

```bash
python scripts/deploy_pages.py --project my-project --branch main
```

## 내용 수정

`data/*.json`을 수정한 뒤 다시 빌드하면 반영됩니다 (`python app.py`로 미리보기 중이면 서버를 재시작하거나 `python scripts/build_static.py` 실행).

- 상단 탭(메뉴): `data/navigation.json` (`label`, `href` — `href`의 `#xxx`와 섹션 `id` 일치)
- 프로젝트/필터: `data/portfolio.json` (`company` 값으로 기업별 그룹화)
- 기업 정보: `data/companies.json`
- 전문성 요약: `data/summary.json`
- 핵심 역량: `data/competencies.json`
- 기술 스택: `data/stacks.json`
- 학력·자격증: `data/education.json`, `data/certifications.json`
- 연락처: `data/contact.json` (`bada0105@naver.com`, `010-7129-3555`)

> 화면 스타일은 [UI Pattern Atlas](https://ui-pattern-atlas.pages.dev/)의 토큰(팔레트 · 타이포그래피 · 룰)을 참조했습니다. 기존 Vue/TypeScript 소스와 Node 빌드 설정은 제거했습니다.
