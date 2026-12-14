# 오늘루틴 (TodayRoutine)

**내 상황에 맞춰 오늘 할 운동을 정해 주는 AI 헬스 코치 웹서비스**

| 항목 | 내용 |
|---|---|
| 배포 주소 | https://todayroutine.replit.app |
| GitHub | https://github.com/2022143002/todayroutine |
| 시연 영상 | https://youtu.be/7r9U713vQCU |
| 개발 | 양혜성 (신구대학교, 2026-2 캡스톤프로젝트3 바이브 코딩) |
| 사용 기술 | Python 3 · Flask · SQLite / PostgreSQL · HTML · CSS · JavaScript · Google Gemini API · Replit |

![오늘루틴 PC 화면](docs/images/00_desktop.png)

---

## 목차

1. [서론: 개발 배경 및 목적](#1-서론-개발-배경-및-목적)
2. [본론: 서비스 구현 상세](#2-본론-서비스-구현-상세)
3. [결론: 한계와 향후 보완, 사용자 피드백](#3-결론-한계와-향후-보완-사용자-피드백)
4. [부록: 실행·배포·테스트 방법](#4-부록-실행배포테스트-방법)

---

## 1. 서론: 개발 배경 및 목적

### 1.1 개발 동기

헬스장에 도착해서 **"오늘 뭐 하지?"** 를 고민하는 시간이 길었다. 지난번에 어느 부위를 했는지, 그때 무게가 쉬웠는지 기억나지 않았고, 인터넷에 있는 루틴은 내 시간·컨디션·헬스장 상황과 맞지 않았다.

- 오늘은 45분밖에 없다.
- 어제 하체를 해서 다리가 뻐근하다.
- 어깨가 살짝 불편하다.
- 하려던 기구에 사람이 있다.

이런 상황은 매일 바뀌는데, 기존 루틴표는 바뀌지 않는다. 그래서 **오늘 상황을 말하면, 내 기록과 몸 상태를 근거로 오늘 할 운동을 정해 주고, 운동 중에도 물어볼 수 있는 코치**를 만들고 싶었다.

### 1.2 유사 서비스 검토

> 아래는 개발 시점의 일반적인 기능을 정리한 것이며, 각 서비스의 최신 기능은 달라질 수 있다.

| 서비스 | 주요 기능 | 오늘루틴과 다른 점 |
|---|---|---|
| Strong, Hevy 등 운동 기록 앱 | 종목·세트 기록, 휴식 타이머, 기록 그래프 | 기록 중심이라 **오늘 무엇을 할지는 사용자가 정해야** 한다 |
| 번핏(Burnfit) 등 국내 기록 앱 | 운동 기록, 볼륨·부위 통계 | 기록·통계 중심. 오늘 상황(시간, 통증, 기구 사용 중)에 맞춘 추천이 아니다 |
| 플랜핏(Planfit), Fitbod 등 AI 루틴 앱 | 회복 상태와 기록으로 루틴 자동 생성 | 앱 설치가 필요하다. **자유 문장으로 오늘 상황을 말하거나, 운동 중 "자리가 없어요"처럼 물어서 루틴을 바로 바꾸는** 흐름은 중심 기능이 아니다 |
| 유튜브·블로그 루틴 | 무료 루틴표, 자세 설명 | 내 기록·몸 상태·가용 시간을 반영하지 않는다 |

**오늘루틴의 차별점**

1. **자유 문장 입력**: "어제 하체 해서 다리가 뻐근하고 어깨가 불편해요"를 그대로 적으면, 지친 부위와 통증 부위를 찾아 루틴에 반영한다.
2. **운동 중 코치 챗봇**: 기구 자리가 없거나 무게가 안 맞으면 물어보고, 답과 함께 나오는 버튼으로 루틴을 바로 고친다.
3. **AI가 지어내지 않게**: AI는 미리 정리한 89개 종목 데이터에서, 내 운동 장소·경력·몸 상태로 거른 후보 안에서만 고른다. AI를 쓸 수 없으면 같은 정보로 기본 규칙 루틴을 만든다.
4. **설치 없는 웹**: 주소만 열면 되고, 원하면 홈 화면에 앱처럼 추가한다(PWA).

### 1.3 대상 사용자와 제공 기능

**대상 사용자**

- 헬스를 시작한 지 얼마 안 돼 루틴 짜기가 어려운 입문·초급자
- 운동은 꾸준히 하지만 매번 무엇을 할지 고민하는 사람
- 시간·컨디션이 자주 바뀌는 직장인, 학생
- 관절이 불편해서 피해야 할 동작이 있는 사람

**제공 기능 요약**

| 구분 | 기능 |
|---|---|
| 핵심 기능 1 | **오늘 루틴 추천**: 시간·컨디션·부위·상황 문장 + 내 기록·몸 상태·선호 → 종목, 무게, 횟수, 세트, 휴식, 예상 시간 |
| 핵심 기능 2 | **운동 중 코치 챗봇**: 대체 종목, 순서 미루기, 무게 조정, 빠진 부위 추가, "이 운동은 왜 해요?" |
| 핵심 기능 3 | **기록과 성장 분석**: 세트별 기록, 휴식 타이머, 추정 1RM 그래프, 개인 최고 기록, 정체 종목, 주간 분할 |
| 개인화 | 내 몸 상태(부위별 괜찮음·조심·아픔), 운동 선호와 이유 분석, 추천하지 않는 종목, 루틴 만족도 평가, 내 운동 속도 |
| 편의 | 회원가입·로그인, 운동 끝 요약 카드, 자세 영상 링크, CSV 내보내기, 홈 화면 설치 |

---

## 2. 본론: 서비스 구현 상세

### 2.1 전체 구조

![서비스 구조도](docs/images/architecture.png)

| 계층 | 사용 기술 | 역할 |
|---|---|---|
| 프론트엔드 | HTML, CSS, JavaScript (프레임워크 없이 직접 작성) | 화면 표시, 버튼 동작, `fetch` 로 서버 API 호출, 휴식 타이머, 그래프(SVG) |
| 백엔드 | Python 3, **Flask** 3, gunicorn(배포), python-dotenv, requests | 화면과 JSON API 제공, 로그인 세션, 입력 검사, 추천 로직, AI 호출 |
| 데이터베이스 | **SQLite**(내 컴퓨터) / **PostgreSQL**(Replit 배포), psycopg | 회원, 내 정보, 운동 기록, 운동 끝 기록, AI 사용 횟수 |
| 운동 데이터 | JSON 파일 (`data/exercises.json`) | 89개 종목의 부위, 장비, 난이도, 반복 범위, 자세 팁, 통증 시 피할 부위, 대체 종목 |
| AI | Google **Gemini API** (REST) | 루틴 추천, 챗봇 답변, 주간 피드백, 선호 이유 분석 |
| 보안 | werkzeug 비밀번호 해시, Flask 서명 세션 쿠키 | 비밀번호 원문 미저장, 로그인 30일 유지, 다른 회원 기록 접근 차단 |
| 배포 | GitHub → Replit (Autoscale + PostgreSQL) | 휴대폰·PC 어디서나 접속 |
| 테스트 | pytest 229개 | SQLite·PostgreSQL 모두에서 통과 확인 |

**요청이 처리되는 흐름 (예: 오늘 루틴 짜기)**

1. 사용자가 `오늘 루틴 짜기` 를 누르면 `static/app.js` 가 `POST /api/routine` 으로 시간·컨디션·부위·상황 문장을 보낸다.
2. `app.py` 가 로그인을 확인하고, DB에서 내 기록·내 정보·최근 운동 평가를 읽는다.
3. `ai_coach.py` 가 `exercise_library.py` 로 후보 종목을 거르고, `progress.py`·`splits.py` 로 성장 상태와 오늘 분할 차례를 붙여 Gemini에 보낸다.
4. AI 답을 검사하고(목록에 없는 종목은 버림) 가용 시간에 맞춘 뒤 JSON으로 돌려준다.
5. `app.js` 가 화면에 루틴 카드를 그린다.

### 2.2 폴더 구조

```
todayroutine/
├─ app.py               백엔드 진입점: 화면, API 주소(라우트), 로그인 확인, AI 사용 횟수 제한, CSV
├─ ai_coach.py          AI 기능: 루틴 추천, 코치 챗봇, 주간 피드백, 선호 이유 분석, AI 실패 시 기본 규칙
├─ exercise_library.py  운동 데이터 읽기, 후보 종목 거르기, 문장에서 통증·지친 부위 찾기, 시작 무게 추정
├─ progress.py          성장 분석: 추정 1RM, 개인 최고, 정체 종목, 쉬어 가는 주, 운동 속도, 만족도 요약
├─ splits.py            주간 분할(전신/상하체/밀기·당기기·하체/부위별)과 오늘 차례
├─ database.py          DB 테이블 만들기와 저장·조회·삭제 (SQLite / PostgreSQL 자동 선택)
├─ data/exercises.json  운동 종목 데이터 89개
├─ templates/index.html 화면 구조 (한 페이지에 4개 탭)
├─ static/
│  ├─ app.js            화면 동작과 서버 호출
│  ├─ style.css         디자인 (어두운 헬스장 테마, 원판 색으로 부위 구분)
│  ├─ sw.js, manifest.webmanifest, icons/   홈 화면 설치(PWA)
├─ tests/               pytest 자동 테스트
├─ docs/images/         보고서 그림
├─ wsgi.py              배포 서버(gunicorn) 실행 파일
├─ .replit              Replit 실행·배포 설정
├─ requirements.txt     필요한 파이썬 패키지
├─ .env.example         API 키 설정 예시 (.env 는 GitHub 에 올리지 않음)
├─ seed.py              시연용 예시 기록 넣기
└─ DEPLOY.md            GitHub·Replit 배포 방법
```

### 2.3 데이터베이스 설계

| 테이블 | 주요 칸 | 설명 |
|---|---|---|
| `users` | id, username, password_hash | 회원. 비밀번호는 해시만 저장 |
| `profiles` | user_id, data(JSON) | 키·몸무게·경력·목표·운동 장소·주 운동 횟수, 몸 상태, 운동 선호, 추천하지 않는 종목 |
| `logs` | user_id, date, name, part, weight, reps, sets, feel, sets_detail | 운동 기록. 세트별 무게·횟수와 체감(쉬움/적당/힘듦) |
| `workouts` | user_id, date, title, planned_minutes, actual_minutes, rating, tags, comment | 루틴 하나를 끝낼 때마다 한 줄: 예상·실제 시간, 만족도 평가 |
| `ai_usage` | user_id, day, count | 회원별 하루 AI 사용 횟수 |

모든 조회·삭제 함수는 `user_id` 를 함께 받는다. 다른 회원의 기록 번호를 보내도 조회·삭제되지 않는다.

### 2.4 핵심 기능 상세

#### 기능 1. 회원가입·로그인과 처음 사용 안내

| 로그인 | 처음 사용 안내 (내 정보) |
|---|---|
| ![로그인](docs/images/01_login.png) | ![처음 사용 안내](docs/images/02_onboarding.png) |

**왜 로그인이 필요한가**: 처음에는 로그인 없이 한 사람만 쓰는 구조였다. 배포해서 여러 사람이 쓰면 운동 기록과 몸 상태가 서로 섞이기 때문에, 아이디·비밀번호 로그인을 넣고 모든 데이터를 회원별로 나눴다. 이메일이나 소셜 로그인(구글·카카오) 대신 **아이디·비밀번호만** 쓴 이유는, 개인정보(이메일·전화번호)를 받지 않아도 되고 외부 서비스 연동 없이 구현할 수 있기 때문이다.

**회원가입·로그인 흐름**

1. 첫 화면에서 `회원가입` 탭 → 아이디, 비밀번호, 비밀번호 확인 입력
2. 서버(`app.py` 의 `signup`)가 입력을 검사한다.
   - 아이디: 영문 소문자·숫자·`_` 4~20자 (대문자로 적어도 소문자로 바꿔 저장)
   - 비밀번호: 8자 이상, 아이디와 같으면 거절
   - 이미 있는 아이디면 "이미 사용 중인 아이디예요"
3. 통과하면 비밀번호를 **해시**로 바꿔 `users` 테이블에 저장하고(`database.create_user`), 바로 로그인 상태가 된다.
4. 처음 로그인한 회원은 **처음 사용 안내** 3단계로 간다: 안내 동의 → 키·몸무게·경력·목표·운동 장소·주 운동 횟수·조심할 부위 → 평소 하던 운동(무게·날짜·체감·좋아요/별로예요)
5. 다음부터는 `로그인` 탭에서 아이디·비밀번호를 넣는다. 한 번 로그인하면 **30일** 동안 유지되어 헬스장에서 매번 입력하지 않아도 된다.

**보안 처리**

| 항목 | 구현 방법 |
|---|---|
| 비밀번호 저장 | 원문을 저장하지 않고 werkzeug 의 `generate_password_hash` 로 만든 **해시**만 저장한다. 로그인할 때는 `check_password_hash` 로 비교한다. DB가 유출돼도 비밀번호 원문은 알 수 없다 |
| 로그인 상태 유지 | Flask **세션 쿠키**에 회원 번호를 넣고 서버의 비밀 열쇠(`SECRET_KEY`)로 서명한다. 사용자가 쿠키를 고쳐 다른 회원 번호로 바꾸면 서명이 맞지 않아 거부된다 |
| 쿠키 보호 | `HttpOnly`(자바스크립트로 쿠키를 읽을 수 없음), `SameSite=Lax`(다른 사이트에서 몰래 요청 보내기 방지), 배포 시 `Secure`(https 에서만 전송) |
| 비밀번호 대입 공격 | 같은 아이디로 5번 틀리면 **60초** 동안 로그인을 막는다 |
| 로그인 확인 | 내 데이터가 오가는 모든 API에 `@login_required` 를 붙였다. 로그인하지 않으면 401 을 돌려주고 화면은 로그인 창으로 돌아간다 |
| 회원별 데이터 분리 | DB 조회·삭제 함수가 모두 `user_id` 를 함께 받는다. 다른 회원의 기록 번호로 삭제를 요청해도 `WHERE id = ? AND user_id = ?` 조건 때문에 지워지지 않는다 (테스트로 확인) |
| 틀린 이유 숨기기 | 아이디가 없는 경우와 비밀번호가 틀린 경우 모두 "아이디 또는 비밀번호가 맞지 않아요"로 똑같이 답해, 어떤 아이디가 가입돼 있는지 알 수 없게 했다 |

**계정 관리** (내 정보 탭 → 계정)

- **로그아웃**: 화면 오른쪽 위 `로그아웃`. 세션을 지운다.
- **비밀번호 바꾸기**: 지금 비밀번호를 맞게 넣어야 새 비밀번호(8자 이상)로 바뀐다.
- **회원 탈퇴**: 비밀번호를 한 번 더 확인한 뒤 운동 기록, 내 정보, 운동 끝 기록, AI 사용 기록까지 **모두 지우고** 계정을 삭제한다.

**관련 코드**: `app.py` 의 `login_required`, `signup`, `login`, `logout`, `password`, `delete_account` / `database.py` 의 `create_user`, `check_user`, `change_password`, `delete_user` / `static/app.js` 의 `showAuth`, `enterApp` / 테스트 `tests/test_auth.py`

**구현 방법 (코드로 보는 로그인)**

로그인은 화면(app.js) → 서버(app.py) → DB(database.py) 세 곳이 나눠 맡는다.

```
[화면 app.js]                    [서버 app.py]                        [DB database.py]
아이디·비밀번호 입력
  └ POST /api/auth/signup ───▶ 입력 검사 (아이디 규칙, 8자 이상)
                                 └ create_user() ─────────────────▶ 비밀번호 해시로 바꿔 users 에 저장
                                 └ session["uid"] = 회원번호
  ◀──── 서명된 쿠키 ─────────── (브라우저에 로그인 쿠키 저장)
GET /api/logs (쿠키 자동 전송) ─▶ @login_required: 쿠키의 uid 확인
                                 └ list_logs(uid) ─────────────────▶ WHERE user_id = uid  (내 기록만)
```

① **DB: 회원 테이블과 비밀번호 해시** (`database.py`)

```python
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,   -- 같은 아이디 중복 가입 불가
    password_hash TEXT NOT NULL,          -- 비밀번호 원문이 아니라 해시만 저장
    created_at    INTEGER NOT NULL
)

def create_user(username, password):
    # generate_password_hash: "pass1234!" → "scrypt:32768:8:1$...(알아볼 수 없는 글자)"
    conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                 (username, generate_password_hash(password), _now()))

def check_user(username, password):
    row = conn.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,)).fetchone()
    if row and check_password_hash(row["password_hash"], password):   # 입력한 비밀번호를 같은 방식으로 해시해 비교
        return row["id"]
    return None
```

② **서버: 세션 설정** (`app.py`). 로그인 상태는 서버가 서명한 쿠키로 유지한다.

```python
app.config.update(
    SECRET_KEY=_secret_key(),                        # 쿠키 서명 열쇠 (.env / Replit Secrets)
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),   # 로그인 유지 30일
    SESSION_COOKIE_HTTPONLY=True,                    # 자바스크립트로 쿠키 읽기 금지
    SESSION_COOKIE_SAMESITE="Lax",                   # 다른 사이트에서 보낸 요청에는 쿠키 안 붙임
    SESSION_COOKIE_SECURE=os.getenv("HTTPS") == "1", # 배포(https)에서만 쿠키 전송
)
```

③ **서버: 회원가입과 로그인** (`app.py`)

```python
USERNAME_RE = re.compile(r"^[a-z0-9_]{4,20}$")

@app.post("/api/auth/signup")
def signup():
    username = data["username"].strip().lower()
    if not USERNAME_RE.match(username): return 오류("아이디는 영문 소문자, 숫자, _ 로 4~20자")
    if len(password) < 8:               return 오류("비밀번호는 8자 이상")
    uid = database.create_user(username, password)
    if not uid:                         return 오류("이미 사용 중인 아이디예요."), 409
    session["uid"] = uid                # 가입하면 바로 로그인
    session.permanent = True            # 30일 유지

@app.post("/api/auth/login")
def login():
    fails, until = _FAILS.get(username, (0, 0))
    if until > time.time():             return 오류("잠시 뒤에 다시 시도"), 429   # 5번 틀리면 60초 잠금
    uid = database.check_user(username, password)
    if not uid:
        _FAILS[username] = (fails + 1, time.time() + 60 if fails + 1 >= 5 else 0)
        return 오류("아이디 또는 비밀번호가 맞지 않아요."), 401
    session["uid"] = uid
```

④ **서버: 로그인한 회원만 통과시키는 데코레이터** (`app.py`). 내 데이터가 오가는 API 위에 `@login_required` 한 줄만 붙이면 된다.

```python
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        uid = session.get("uid")
        if not uid or not database.get_user(uid):     # 쿠키가 없거나, 탈퇴한 회원이면
            return jsonify(error="로그인이 필요해요."), 401
        g.uid = uid                                   # 이 요청 동안 '지금 회원 번호'
        return view(*args, **kwargs)
    return wrapper

@app.get("/api/logs")
@login_required
def get_logs():
    return jsonify(database.list_logs(g.uid))         # 항상 내 번호로만 조회
```

⑤ **화면: 로그인 창과 자동 로그아웃 처리** (`static/app.js`)

```javascript
// 모든 서버 요청은 api() 하나로 보낸다. 쿠키는 브라우저가 자동으로 붙인다.
async function api(path, opts={}){
  const res = await fetch(path, {headers:{"Content-Type":"application/json"}, credentials:"same-origin", ...opts});
  if(res.status===401 && !path.startsWith("/api/auth/")) showAuth("로그인이 끝났어요. 다시 로그인해 주세요.");
  ...
}

// 로그인/가입 버튼
$("#authForm").addEventListener("submit", async e=>{
  e.preventDefault();
  await api(`/api/auth/${authMode}`, {method:"POST", body:JSON.stringify({username, password})});
  await enterApp();   // 내 정보가 없으면 처음 사용 안내, 있으면 오늘 루틴 화면
});
```

⑥ **테스트로 확인** (`tests/test_auth.py`): 로그인 없이 API 호출 시 401, 아이디·비밀번호 규칙, **A 회원의 기록을 B 회원이 보거나 지울 수 없음**, 5번 실패 시 잠금, 비밀번호 변경과 탈퇴를 자동으로 검사한다.

> 위 코드는 설명을 위해 핵심 줄만 남긴 것이다. 전체 코드는 각 파일에서 볼 수 있다.

#### 기능 2. 오늘 루틴 추천 (핵심 기능 1)

| 오늘 상황 입력 | 추천 결과 |
|---|---|
| ![오늘 상황 입력](docs/images/03_today_input.png) | ![추천 루틴](docs/images/04_routine.png) |

**처리 과정** (`ai_coach.make_routine`)

1. **문장 분석**: "어깨가 불편해요" → 통증 부위 어깨, "다리가 뻐근해요" → 지친 부위 하체 (`exercise_library.pains_in_text`, `sore_parts_in_text`)
2. **후보 거르기**: 운동 장소에 있는 장비, 경력에 맞는 난이도, 아픈 부위에 부담 없는 종목만 남긴다 (`exercise_library.candidates`)
3. **무게 계산**: 지난 기록의 체감이 쉬움이면 증량, 힘듦이면 유지. 기록이 없으면 몸무게·성별·경력으로 추정 (`_suggest_weight`)
4. **AI 요청**: 내 정보, 오늘 상황, 최근 3주 기록, 주간 분할 차례, 정체 종목, 운동 선호, 지난 루틴 평가, 내 운동 속도, 후보 종목표를 보내고 **후보 안에서만** 고르게 한다. 말투 규칙(과장·느낌표 금지)도 함께 보낸다.
5. **검증·시간 맞추기**: 목록에 없는 종목은 버리고, 예상 시간(워밍업 5분 포함)을 가용 시간의 **75~100%** 로 맞춘다. 길면 휴식·세트·종목을 줄이고, 짧으면 종목·세트를 더한다 (`_fit_time`)
6. **기본 규칙**: AI 키가 없거나, 오류가 나거나, 하루 사용 횟수를 다 쓰면 같은 정보로 규칙 기반 루틴을 만든다 (`rule_routine`). 화면에 `AI 추천` / `기본 규칙` 배지가 표시된다.

**예상 시간 계산**: 종목마다 `세트 × (횟수 × 4초) + (세트 − 1) × 휴식 + 준비 시간(바벨 3분, 맨몸 30초, 그 외 1분)` 에 **내 운동 속도**를 곱한다.

#### 기능 3. 운동 중 모드와 코치 챗봇 (핵심 기능 2)

| 세트 체크·휴식 타이머 | 코치에게 묻기 (PC 화면 오른쪽) |
|---|---|
| ![운동 중 모드](docs/images/05_workout_mode.png) | ![챗봇](docs/images/00_desktop.png) |

- 세트마다 `완료` 를 누르면 휴식 타이머가 시작되고, 끝나면 소리·진동으로 알린다. 운동 중에는 화면이 꺼지지 않게 요청한다.
- 종목마다 `자세 팁`, `자세 영상 보기`(유튜브 검색 결과로 연결, 영상을 복사하지 않음), `기구가 사용 중이면` 대체 종목 버튼이 있다.
- **챗봇** (`ai_coach.coach_chat`): 현재 루틴(고친 무게 포함), 바꿀 수 있는 종목, 최근 대화를 AI에 보낸다. AI는 답과 함께 **변경 제안**(바꾸기, 추가, 맨 뒤로, 오늘 빼기, 무게 변경, 앞으로 추천 안 하기)을 보내고, 화면에 버튼으로 나온다.
- 서버가 제안을 검증한다(`_check_actions`). 루틴에 없는 종목이나 후보 밖 종목으로 바꾸자는 제안은 버린다.
- AI 없이도 자리 없음, 기구 없음, 무게, 통증, "후면 어깨는 안 하나요?", "이 운동은 왜 해요?" 같은 질문에 규칙으로 답한다.

#### 기능 4. 운동 끝 요약 카드와 루틴 만족도 평가

![요약 카드와 평가](docs/images/07_summary.png)

- 기록을 저장하면 운동 시간, 세트 수, 총 볼륨(무게×횟수), 개인 최고 기록 수, 종목별 결과, 이번 주 목표 진행이 나온다. `요약 복사하기` 로 글로 복사할 수 있다.
- 별점(1~5), 이유 태그(좋았어요, 너무 힘들었어요, 너무 쉬웠어요, 시간이 부족했어요, 지루했어요, 기구가 붐볐어요), 한 줄 평을 남긴다.
- **추천 반영**: 평가는 다음 루틴 요청 때 AI에 함께 간다. AI를 못 쓸 때도 일주일 안에 '너무 힘들었어요'를 남겼다면 무게를 5% 낮춘다.

#### 기능 5. 실제 운동 시간 반영 (내 운동 속도)

- 첫 세트를 완료한 때부터 저장할 때까지를 실제 시간으로 재고, 같은 구간의 예상 시간과 함께 저장한다.
- **운동 속도 = 실제 ÷ 예상** 을 최근 5번의 **중앙값**으로 계산한다. 한 번의 이상한 값에 흔들리지 않게 0.6~1.6 으로 자르고, 기록이 2번 이상일 때만 쓴다 (`progress.pace`).
- 운동 속도가 1.3이면 예상 시간을 1.3배로 계산해서 종목 수와 세트를 줄인다. 화면에 `내 속도 1.3배 반영` 이 표시된다.

#### 기능 6. 기록과 성장 분석 (핵심 기능 3)

| 이번 주 계획 | 종목별 성장 그래프 |
|---|---|
| ![주간 계획](docs/images/08_week_plan.png) | ![성장 그래프](docs/images/09_growth.png) |

| 루틴 평가와 운동 속도 | AI 주간 피드백 |
|---|---|
| ![평가 요약](docs/images/10_review.png) | ![주간 피드백](docs/images/11_feedback.png) |

- **주간 분할** (`splits.py`): 주 운동 횟수에 맞춰 전신 / 밀기·당기기·하체 / 상하체 / 부위별을 정하고, 마지막 운동 부위로 오늘 차례를 정한다.
- **추정 1RM** (`progress.py`): Epley 공식 `무게 × (1 + 횟수 ÷ 30)` 으로 종목별 성장 그래프를 그린다.
- **개인 최고 기록**은 저장할 때 바로 알리고, **정체 종목**(최근 3번 기록이 늘지 않음)은 AI에 변화를 주라고 알린다.
- 최근 2주 기록의 60% 이상이 '힘듦'이면 **쉬어 가는 주**를 권하고 무게를 15% 낮춘다.

#### 기능 7. 내 몸 상태와 운동 선호

| 내 몸 상태 | 기록 탭 |
|---|---|
| ![내 몸 상태](docs/images/12_body.png) | ![기록 탭](docs/images/13_log.png) |

- 어깨, 허리, 고관절, 무릎, 발목, 손목, 팔꿈치, 목을 `괜찮음 / 조심 / 아픔` 으로 고른다. 아픔이면 그 부위에 부담 주는 종목을 빼고, 조심이면 뒤로 미룬다. 14일이 지나면 "지금은 어떤가요?" 하고 다시 묻는다.
- 종목마다 `좋아요 / 별로예요` 와 이유 한 줄을 남기면 AI가 이유를 분류한다(통증·불편, 지루함, 자극이 잘 옴 등). 통증 때문에 별로인 종목은 빼고, 좋아요 종목은 먼저 넣는다.
- 코치에게 "우리 헬스장에 ○○ 기구가 없어요"라고 하면 **추천하지 않는 종목**에 넣을 수 있다.

#### 기능 8. 운영 기능: AI 사용 횟수 제한, CSV 내보내기

- 공개 배포하면 누구나 가입해 AI를 부를 수 있어서, 회원마다 하루 **30회**, 사이트 전체 하루 **500회**로 제한한다(`.env` / Secrets 로 변경). 넘으면 기본 규칙으로 추천하고 이유를 알려 준다. 내 정보 탭에 `오늘 AI 사용 3/30회` 가 표시된다.
- **내 정보 → 기록 내려받기 (CSV)**: 날짜, 종목, 무게, 횟수, 세트, 체감, 세트별 기록, 추정 1RM 을 엑셀에서 바로 열리는 CSV(UTF-8 BOM)로 내려받는다.

### 2.5 API 목록

| 방식 | 주소 | 하는 일 |
|---|---|---|
| POST | /api/auth/signup, /api/auth/login, /api/auth/logout | 회원가입, 로그인, 로그아웃 |
| GET | /api/auth/me | 지금 로그인한 계정과 오늘 AI 사용 횟수 |
| POST | /api/auth/password, /api/auth/delete | 비밀번호 바꾸기, 회원 탈퇴 |
| GET | /api/exercises | 운동 종목 데이터 |
| GET / PUT | /api/profile | 내 정보 조회 / 저장 |
| POST | /api/profile/body, /api/profile/prefs, /api/profile/excluded | 몸 상태, 운동 선호, 추천하지 않는 종목 |
| GET / POST / DELETE | /api/logs, /api/logs/&lt;id&gt; | 운동 기록 조회 / 추가 / 삭제 |
| GET | /api/logs.csv | 운동 기록 CSV 내려받기 |
| GET / POST | /api/workouts | 운동 끝 기록(예상·실제 시간) 조회 / 저장, 운동 속도, 평가 요약 |
| POST | /api/workouts/&lt;id&gt;/rating | 루틴 만족도 평가 |
| POST | /api/routine | 오늘 루틴 추천 |
| POST | /api/chat | 코치 챗봇 |
| POST | /api/feedback | AI 주간 피드백 |
| GET | /api/progress, /api/split | 성장 기록, 주간 분할 |

### 2.6 AI 활용과 안전장치

| 문제 | 대응 |
|---|---|
| AI가 없는 종목을 지어냄 | 후보 종목 id 로만 고르게 하고, 서버에서 다시 검사해 버린다 |
| 시간 계산이 틀림 | AI가 준 세트·휴식을 서버가 다시 계산해 가용 시간 75~100% 로 맞춘다 |
| 과장된 말투 ("폭발", "쥐어짜는") | 프롬프트에 나쁜 예·좋은 예를 넣고, 제목은 코드가 만들며, 느낌표·이모지를 지운다 |
| AI 서버 오류(404·503)·키 없음·한도 초과 | 모델 자동 선택, 재시도, 예비 모델 → 그래도 안 되면 기본 규칙 |
| API 키 노출 | 키는 `.env`(내 컴퓨터)·Replit Secrets(배포)에만 저장. `.gitignore` 로 GitHub 업로드 차단 |
| 과도한 호출 | 회원별·사이트 전체 하루 횟수 제한 |

### 2.7 시연 영상

[![시연 영상](docs/images/00_desktop.png)](https://youtu.be/7r9U713vQCU)

영상 주소: https://youtu.be/7r9U713vQCU

시연 순서: ① 회원가입과 처음 사용 안내 → ② 상황 문장으로 오늘 루틴 짜기 (AI 추천) → ③ 코치에게 "자리가 없어요" 묻고 버튼으로 종목 바꾸기

---

## 3. 결론: 한계와 향후 보완, 사용자 피드백

### 3.1 개발 중 직접 사용하며 받은 피드백과 반영

개발하면서 직접 써 보고 발견한 문제를 바로 고쳤다.

| 써 보고 느낀 점 | 반영한 내용 |
|---|---|
| 처음 입력하지 않은 운동이 기록에 들어가 있었다 | 예시 기록 자동 삽입을 없애고, 시연용은 `seed.py` 로 분리 |
| AI 답변이 매번 비슷하고 AI 같지 않았다 | 상황 문장, 기록, 체감을 근거로 답하게 프롬프트를 바꾸고 종목 데이터를 89개로 늘림 |
| "볼륨 폭발 루틴" 같은 과장된 문구가 우스워 보였다 | 말투 규칙, 코드가 만드는 제목, 느낌표·이모지 제거 |
| 60분을 골랐는데 36분짜리 루틴이 나왔다 | 가용 시간 75~100% 로 맞추는 기능 |
| "우리 헬스장에 기구가 없어요"를 "자리가 없다"로 이해했다 | 일시적(자리 없음)과 영구적(기구 없음)을 나누고 `앞으로 추천 안 하기` 추가 |
| "후면 어깨는 안 하나요?"를 알아듣지 못했다 | 빠진 부위·종목 질문 인식과 `추가하기` 버튼 |
| 허리가 나아도 고칠 곳이 없었다 | 내 정보에 `내 몸 상태` (부위별 상태, 변경 기록, 14일 뒤 다시 묻기) |
| 기록이 다른 사람 것과 섞일 것 같았다 | 회원가입·로그인, 회원별 데이터 분리 |
| 같은 운동도 좋고 싫음이 있다 | 운동 선호와 이유 분석을 추천에 반영 |

### 3.2 다른 사용자 피드백

배포 주소를 지인 1명(사용자 A)에게 주고 직접 써 보게 한 뒤 의견을 받았다.

| 구분 | 사용자 A 의견 |
|---|---|
| 좋았던 점 | 운동 종류가 생각보다 많다. |
| 좋았던 점 | 추천해 주는 루틴이 꽤 괜찮다. |
| 불편한 점 | 자기 헬스장에는 없는 기구를 쓰라고 할 때가 많다. |

**분석과 반영**

- **종목 수와 루틴 품질**: 89개 종목 데이터와, 기록·상황을 근거로 후보 안에서만 고르게 한 방식이 실제 사용자에게도 긍정적으로 받아들여졌다.
- **없는 기구 문제**: 지금은 운동 장소를 헬스장·홈짐·맨몸 세 가지로만 나눠서, 헬스장마다 다른 기구 상황을 미리 알 수 없다. 현재 서비스에서는 다음 방법으로 대응할 수 있다.
  - 운동 중 종목 카드의 `기구가 사용 중이면` 대체 종목 버튼으로 바로 바꾸기
  - 코치에게 "우리 헬스장에 ○○ 기구가 없어요"라고 말하면 `앞으로 추천하지 않기` 버튼이 나오고, 이후 추천에서 빠진다 (내 정보 → 추천하지 않는 종목)
  - 다만 이 방법은 **없는 기구를 한 번 추천받은 뒤에야** 막을 수 있다는 한계가 있다.
- **반영 계획**: 처음 사용 안내에 **"우리 헬스장 기구 체크"** 단계를 추가해, 바벨·스미스머신·케이블·레그프레스 같은 주요 기구가 있는지 미리 고르게 한다. 없다고 고른 기구를 쓰는 종목은 처음부터 후보에서 뺀다. 나아가 같은 헬스장 사용자끼리 기구 목록을 공유하는 기능으로 확장한다 (3.4 향후 보완 사항).

### 3.3 서비스의 한계

- **의학적 판단이 아니다**: 통증 부위는 사용자가 고른 값과 문장의 단어로만 판단한다. 부상 진단이나 재활 처방을 대신할 수 없다.
- **종목 데이터가 고정되어 있다**: 89개 종목 밖의 운동은 추천하지 못하고, 헬스장마다 다른 기구 상황은 사용자가 '추천하지 않는 종목'으로 알려 줘야 한다.
- **AI 의존과 비용**: Gemini 무료 한도에 걸리거나 서버가 붐비면 기본 규칙으로 바뀌어 추천의 다양성이 줄어든다.
- **시간 측정의 오차**: 실제 시간은 첫 세트 완료부터 저장까지라서, 저장을 늦게 누르면 길게 잡힌다(0.6~1.6배로 제한해 영향을 줄임).
- **체감 입력에 의존**: 쉬움/적당/힘듦은 주관적이라 같은 무게도 사람마다 다르게 적는다.
- **오프라인 미지원**: 홈 화면에 설치해도 루틴 추천과 기록에는 인터넷 연결이 필요하다.
- **로그인 보안의 한계**: 비밀번호 찾기(재설정) 기능이 없어 잊어버리면 새로 가입해야 한다. 로그인 실패 횟수는 서버 메모리에 저장해서, 서버가 다시 켜지거나 여러 서버 프로세스로 나뉘면 횟수가 초기화될 수 있다.

### 3.4 향후 보완 사항

- 우리 헬스장 기구 체크 (사용자 피드백 반영): 처음 사용 안내에서 있는 기구를 미리 골라, 없는 기구를 쓰는 종목은 처음부터 추천하지 않기
- 헬스장별 기구 목록 공유: 같은 헬스장 사용자끼리 있는 기구·없는 기구를 공유
- 식단 기록 연동: 목표(근비대·다이어트)에 맞춘 단백질·칼로리 안내
- 실제 사용자 테스트를 늘려 무게 증량 규칙과 시간 계산 계수 조정
- 오프라인 기록 저장 후 연결되면 서버로 보내기
- 비밀번호 재설정(이메일 인증 선택), 로그인 실패 횟수를 DB에 저장
- 자주 쓰는 종목에는 업로더가 허용한 공식 임베드 영상으로 자세 안내

---

## 4. 부록: 실행·배포·테스트 방법

### 4.1 내 컴퓨터(PyCharm)에서 실행

1. PyCharm → **File > Open** → `todayroutine` 폴더
2. 가상환경(venv)을 만들지 묻는 알림이 뜨면 **OK** (안 뜨면 **Settings > Project > Python Interpreter > Add Interpreter > Virtualenv**)
3. 아래 **Terminal** 에서 `python -m pip install -r requirements.txt`
4. `.env.example` 을 복사해 `.env` 로 이름을 바꾸고 `GEMINI_API_KEY` 입력 (https://aistudio.google.com/apikey). 키가 없어도 기본 규칙으로 동작한다.
5. `app.py` 를 열고 ▶ **Run** → http://127.0.0.1:5000

시연용 예시 기록: 회원가입 후 `python seed.py 아이디`

### 4.2 배포 (GitHub → Replit)

[DEPLOY.md](DEPLOY.md) 참고. 요약:

1. PyCharm **Git → GitHub → GitHub에서 프로젝트 공유** 로 업로드 (`.env` 는 자동 제외)
2. Replit **Import from GitHub** → **Database(PostgreSQL)** 만들기 → **Secrets** 에 `GEMINI_API_KEY`, `SECRET_KEY`, `HTTPS=1`
3. **Run** 으로 확인 → **Deploy(Autoscale)** → https://todayroutine.replit.app

### 4.3 테스트

```
python -m pip install -r requirements-dev.txt
python -m pytest
```

- 229개 테스트: 계정 분리, 가용 시간 범위(192가지 조합), 몸 상태, 선호, 챗봇, 성장 기록, 분할, 운동 속도, 평가, CSV, AI 사용 횟수
- 테스트는 임시 DB를 쓰고 AI 호출을 막아 두어 실제 기록과 API 사용량에 영향이 없다.
- PostgreSQL 로 시험: `TEST_DATABASE_URL=postgresql://... python -m pytest`

### 4.4 운동 종목 추가

`data/exercises.json` 의 `exercises` 목록에 아래 형식으로 추가하고 서버를 다시 켠다.

```json
{
 "id": "cable_fly_low", "name": "로우 케이블 플라이", "aliases": ["로우 플라이"],
 "part": "가슴", "area": "윗가슴", "muscles": ["대흉근 상부"], "type": "고립",
 "equipment": "케이블", "level": 1, "rep_range": "12-15", "start_ratio": 0.08, "increment": 2.5,
 "cue": "아래에서 위로 쓸어 올린다.", "avoid_if_pain": ["어깨"], "alternatives": ["incline_dumbbell_press"]
}
```

### 4.5 자주 나는 오류

- `ModuleNotFoundError: No module named 'flask'` → 패키지 설치를 안 했거나 PyCharm 인터프리터가 다른 환경이다.
- 루틴 위에 "AI를 쓰지 못해 기본 규칙으로…" → 안내 문구의 이유를 확인한다(키 없음, 404 모델, 503 서버 붐빔, 429 무료 한도, 오늘 사용 횟수 소진).
- 로그인이 자꾸 풀림(배포) → Replit Secrets 에 `SECRET_KEY` 가 있는지 확인한다.
- 배포 후 회원·기록이 사라짐 → `DATABASE_URL`(PostgreSQL) 없이 배포한 경우다. DEPLOY.md 3단계 확인.