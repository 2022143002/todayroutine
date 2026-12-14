# 오늘루틴 배포하기 (GitHub → Replit)

과제 제출에는 **GitHub 주소**와 **Replit 으로 배포한 웹페이지 주소**가 필요해요.
순서: ① 내 컴퓨터의 코드를 GitHub 에 올린다 → ② Replit 이 GitHub 에서 코드를 가져온다 → ③ Replit 에서 배포한다.

> Replit·GitHub 화면의 메뉴 이름은 바뀔 수 있어요. 비슷한 이름의 메뉴를 찾아 주세요.

---

## 0. 올리기 전에 꼭 확인 (API 키 보호)

- `.env` 파일은 **절대 올리지 않아요**. 제미나이 키가 들어 있어요.
- `.gitignore` 에 `.env`, `*.db`, `.secret_key`, `.venv` 가 적혀 있어서 아래 PyCharm 방법으로 올리면 자동으로 빠져요.
- GitHub 웹사이트에 파일을 끌어다 놓는 방법은 `.gitignore` 를 무시해요. 그 방법을 쓸 때는 `.env` 를 빼고 올리세요.
- 실수로 올렸다면 키를 바로 삭제하고 AI Studio 에서 새로 만드세요. 지워도 GitHub 기록에 남아요.

## 1. GitHub 에 올리기 (PyCharm)

1. PyCharm 에서 프로젝트를 연다.
2. 위 메뉴 **Git → GitHub → GitHub에서 프로젝트 공유** (영어: Share Project on GitHub)
   - 메뉴에 Git 이 없으면 **VCS → 버전 관리 통합 활성화 → Git** 을 먼저 고른다.
3. GitHub 계정 로그인 → 저장소 이름 `todayroutine`, **비공개(Private) 체크 해제** (교수님이 볼 수 있게) → 공유
4. 올릴 파일 목록에 `.env`, `todayroutine.db` 가 **없는지** 확인하고 → 추가
5. 브라우저에서 `https://github.com/내아이디/todayroutine` 이 열리면 성공

코드를 고친 뒤 다시 올릴 때: **Git → 커밋**(메시지 적기) → **Git → 푸시**

## 2. Replit 으로 가져오기

1. https://replit.com 로그인 → **Create App**(또는 + 버튼) → **Import from GitHub**
2. GitHub 연결을 허락하고 `todayroutine` 저장소 선택 → Import
3. Replit Agent(AI)가 코드를 바꾸자고 하면 **거절**하세요. 이미 Replit 설정 파일(`.replit`)이 들어 있어요.

## 3. 데이터베이스 만들기 (PostgreSQL)

Replit 배포 서버는 다시 켜질 때 파일이 초기화될 수 있어요. 그래서 회원·기록은 파일(SQLite)이 아니라 **PostgreSQL** 에 저장해요.

1. 왼쪽 **Tools**(도구) → **Database** (PostgreSQL) → **Create a database**
2. 만들면 `DATABASE_URL` 이 자동으로 설정돼요. 코드는 이 값이 있으면 알아서 PostgreSQL 을 써요.
3. 테이블은 앱이 처음 켜질 때 자동으로 만들어져요.

## 4. 비밀 값 넣기 (Secrets)

왼쪽 **Tools → Secrets** 에서 하나씩 추가 (`.env` 파일은 만들지 않아요)

| Key | Value |
|---|---|
| `GEMINI_API_KEY` | 내 제미나이 키 |
| `AI_PROVIDER` | `gemini` |
| `SECRET_KEY` | 아무 긴 무작위 글자 (아래 방법) |
| `HTTPS` | `1` |
| `AI_DAILY_LIMIT` | `30` (회원 한 명이 하루에 AI를 부를 수 있는 횟수, 생략 가능) |

`SECRET_KEY` 만들기: Replit **Shell** 에서 `python -c "import secrets; print(secrets.token_hex(32))"`
> SECRET_KEY 가 없으면 서버가 다시 켜질 때마다 모두 로그아웃돼요.

## 5. 실행해 보기

위쪽 **Run** 버튼 → 오른쪽 미리보기(Webview)에 로그인 화면이 나오면 성공.
회원가입 → 루틴 만들기까지 해 보고, AI 추천 배지가 뜨는지 확인하세요.

## 6. 배포하기 (Deploy)

1. 위쪽 **Deploy**(또는 Publish) → **Autoscale** 선택
2. 실행 명령은 `.replit` 에 적혀 있어서 그대로 두면 돼요
   (`gunicorn --bind 0.0.0.0:5000 wsgi:application`)
3. Secrets 가 배포에도 들어갔는지 확인 (`GEMINI_API_KEY`, `SECRET_KEY`, `HTTPS`, `DATABASE_URL`)
   - 배포용 데이터베이스가 따로 만들어지는 경우가 있어요. 배포 설정에 `DATABASE_URL` 이 보이면 그대로 두세요.
4. Deploy → 끝나면 `https://○○○.replit.app` 주소가 생겨요. **이 주소를 과제에 제출**해요.

> 배포(Deploy)는 Replit 요금제에 따라 유료일 수 있어요. 결제 화면이 나오면 진행 전에 요금을 확인하세요.

## 7. 휴대폰에 앱처럼 설치

- **안드로이드(크롬)**: 주소 접속 → 오른쪽 위 ⋮ → **홈 화면에 추가** (또는 '앱 설치')
- **아이폰(사파리)**: 주소 접속 → 아래 공유 버튼 → **홈 화면에 추가**

## 8. 코드를 고친 뒤 다시 배포

PyCharm 에서 커밋·푸시 → Replit 왼쪽 **Git** 도구에서 **Pull** → **Deploy** 다시 누르기.
CSS·JS 주소에 수정 시각이 붙어서 휴대폰에서는 새로고침만 하면 새 화면이 나와요.

---

## 같은 와이파이에서 빠르게 확인만 (배포 없이)

1. `.env` 에 `HOST=0.0.0.0` 추가 → PyCharm 에서 app.py 다시 실행
2. PowerShell 에서 `ipconfig` → `IPv4 주소` 확인 (예: 192.168.0.12)
3. 같은 와이파이의 휴대폰에서 `http://192.168.0.12:5000` 접속

## 오류가 날 때

- **Replit 미리보기가 하얀 화면**: 아래 Console 의 빨간 글씨를 확인. `ModuleNotFoundError` 면 Shell 에서 `pip install -r requirements.txt`
- **로그인이 자꾸 풀림**: Secrets 에 `SECRET_KEY` 가 있는지 확인
- **AI 대신 '기본 규칙'만 나옴**: 루틴 위의 안내 문구를 확인. 키가 없거나, 오늘 AI 사용 횟수를 다 썼거나, 제미나이 무료 한도에 걸린 경우예요. AI 가 안 돼도 기본 규칙으로 서비스는 계속 동작해요.
- **회원·기록이 사라짐**: `DATABASE_URL` 없이 배포하면 SQLite 파일에 저장돼서 재배포 때 지워져요. 3단계를 확인하세요.
