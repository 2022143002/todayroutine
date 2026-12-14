"""오늘루틴 - Flask 서버

실행: PyCharm 에서 app.py 를 열고 ▶ Run  (또는 터미널에서 python app.py)
접속: http://127.0.0.1:5000
"""
import csv
import io
import os
import re
import secrets
import time
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, g, has_request_context, jsonify, render_template, request, send_from_directory, session

import ai_coach
import database
import exercise_library as lib
import progress
import splits
from ai_coach import analyze_preference, coach_chat, make_feedback, make_routine

# app.py 와 같은 폴더의 .env 를 읽는다. override=True: 컴퓨터에 같은 이름의 값이 있어도 .env 가 우선
BASE = Path(__file__).parent
ENV_PATH = BASE / ".env"
load_dotenv(ENV_PATH, override=True, encoding="utf-8-sig")
if not ENV_PATH.exists() and not os.getenv("GEMINI_API_KEY") and not os.getenv("ANTHROPIC_API_KEY"):
    print(f"[경고] {ENV_PATH} 파일도, AI 키 환경변수도 없어요. AI 대신 기본 규칙으로 루틴을 만듭니다.")


def _secret_key():
    """로그인 상태(세션)를 암호화하는 열쇠. .env 에 SECRET_KEY 가 없으면 한 번 만들어 파일로 보관한다."""
    if os.getenv("SECRET_KEY"):
        return os.getenv("SECRET_KEY")
    path = BASE / ".secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


app = Flask(__name__)
app.json.ensure_ascii = False  # 한글이 \uXXXX 로 깨지지 않게
app.config.update(
    SECRET_KEY=_secret_key(),
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),  # 로그인 유지 30일
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS") == "1",  # 배포(https)할 때 .env 에 HTTPS=1
)


@app.context_processor
def asset_version():
    """CSS·JS 주소 뒤에 ?v=수정시각 을 붙여, 파일을 바꾸면 브라우저가 새 파일을 받게 한다 (Ctrl+F5 불필요)"""
    def static_v(filename):
        path = BASE / "static" / filename
        v = int(path.stat().st_mtime) if path.exists() else 0
        return f"/static/{filename}?v={v}"
    return {"static_v": static_v}


@app.get("/sw.js")
def service_worker():
    """서비스 워커는 사이트 전체(/)를 담당해야 해서 /static 이 아니라 / 에서 내보낸다."""
    res = send_from_directory(BASE / "static", "sw.js", mimetype="application/javascript")
    res.headers["Cache-Control"] = "no-cache"
    return res
database.init_db()


# ------------------------------------------------------------- AI 사용 횟수 제한
# 공개 배포하면 누구나 가입해서 AI를 부를 수 있다. 제미나이 무료 한도와 API 키를 지키려고
# 회원마다 하루 횟수(AI_DAILY_LIMIT)와 사이트 전체 하루 횟수(AI_DAILY_TOTAL)를 정한다.
# 한도를 넘으면 AI 대신 기본 규칙으로 추천한다.
def ai_limits():
    return int(os.getenv("AI_DAILY_LIMIT", "30")), int(os.getenv("AI_DAILY_TOTAL", "500"))


def _ai_gate():
    if not has_request_context() or not getattr(g, "uid", None):
        return None
    key = "ANTHROPIC_API_KEY" if os.getenv("AI_PROVIDER", "gemini").lower() == "anthropic" else "GEMINI_API_KEY"
    if not os.getenv(key):
        return None  # 키가 없으면 어차피 AI를 못 쓰니 횟수를 세지 않는다
    per_user, total = ai_limits()
    today = date.today().isoformat()
    if database.ai_count(g.uid, today) >= per_user:
        return f"오늘 AI 사용 횟수({per_user}회)를 다 썼어요. 내일 다시 쓸 수 있고, 그동안은 기본 규칙으로 추천해요."
    if database.ai_total(today) >= total:
        return "오늘 사이트 전체 AI 사용량이 많아 기본 규칙으로 추천해요. 내일 다시 AI를 쓸 수 있어요."
    database.ai_use(g.uid, today)
    return None


ai_coach.AI_GATE = _ai_gate


def _ai_usage():
    per_user, _ = ai_limits()
    used = database.ai_count(g.uid, date.today().isoformat())
    return {"used": used, "limit": per_user, "left": max(0, per_user - used)}


# ------------------------------------------------------------- 로그인 확인
def login_required(view):
    """로그인한 회원만 쓸 수 있는 API. g.uid 에 회원 번호를 넣어 준다."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        uid = session.get("uid")
        if not uid or not database.get_user(uid):
            session.clear()
            return jsonify(error="로그인이 필요해요."), 401
        g.uid = uid
        return view(*args, **kwargs)
    return wrapper


USERNAME_RE = re.compile(r"^[a-z0-9_]{4,20}$")
_FAILS = {}  # 아이디별 로그인 실패 횟수 {아이디: (횟수, 잠금 해제 시각)}


@app.post("/api/auth/signup")
def signup():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", ""))
    if not USERNAME_RE.match(username):
        return jsonify(error="아이디는 영문 소문자, 숫자, _ 로 4~20자여야 해요."), 400
    if len(password) < 8:
        return jsonify(error="비밀번호는 8자 이상이어야 해요."), 400
    if password == username:
        return jsonify(error="비밀번호를 아이디와 다르게 정해 주세요."), 400
    uid = database.create_user(username, password)
    if not uid:
        return jsonify(error="이미 사용 중인 아이디예요."), 409
    session.clear()
    session.permanent = True
    session["uid"] = uid
    return jsonify(id=uid, username=username), 201


@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", ""))
    fails, until = _FAILS.get(username, (0, 0))
    if until > time.time():
        return jsonify(error=f"로그인에 여러 번 실패했어요. {int(until - time.time()) + 1}초 뒤에 다시 시도해 주세요."), 429
    uid = database.check_user(username, password)
    if not uid:
        fails += 1
        _FAILS[username] = (fails, time.time() + 60 if fails >= 5 else 0)
        return jsonify(error="아이디 또는 비밀번호가 맞지 않아요."), 401
    _FAILS.pop(username, None)
    session.clear()
    session.permanent = True
    session["uid"] = uid
    return jsonify(id=uid, username=username)


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/auth/me")
@login_required
def me():
    return jsonify({**database.get_user(g.uid), "ai": _ai_usage()})


@app.post("/api/auth/password")
@login_required
def password():
    data = request.get_json(silent=True) or {}
    new = str(data.get("new", ""))
    if len(new) < 8:
        return jsonify(error="새 비밀번호는 8자 이상이어야 해요."), 400
    if not database.change_password(g.uid, str(data.get("old", "")), new):
        return jsonify(error="지금 비밀번호가 맞지 않아요."), 400
    return jsonify(ok=True)


@app.post("/api/auth/delete")
@login_required
def delete_account():
    data = request.get_json(silent=True) or {}
    user = database.get_user(g.uid)
    if not database.check_user(user["username"], str(data.get("password", ""))):
        return jsonify(error="비밀번호가 맞지 않아요."), 400
    database.delete_user(g.uid)
    session.clear()
    return jsonify(ok=True)


# ------------------------------------------------------------- 화면
@app.route("/")
def index():
    return render_template("index.html")


# ------------------------------------------------------------- 운동 정보 (data/exercises.json)
@app.get("/api/exercises")
def exercises():
    return jsonify(lib.EXERCISES)


# ------------------------------------------------------------- 내 정보
PROFILE_CHOICES = {
    "sex": ("남", "여"),
    "experience": ("입문", "초급", "중급"),
    "goal": ("근비대", "근력", "다이어트", "체력·건강"),
    "place": ("헬스장", "홈짐", "맨몸"),
}


@app.get("/api/profile")
@login_required
def get_profile():
    return jsonify(database.get_profile(g.uid))


@app.put("/api/profile")
@login_required
def put_profile():
    data = request.get_json(silent=True) or {}

    def num(key, lo, hi):
        try:
            v = float(data.get(key))
        except (TypeError, ValueError):
            return None
        if not lo <= v <= hi:
            return None
        return int(v) if key in ("age", "days_per_week") else v

    profile = {
        "nickname": str(data.get("nickname", "")).strip()[:20],
        "age": num("age", 10, 100),
        "height": num("height", 100, 230),
        "weight": num("weight", 30, 250),
        "days_per_week": num("days_per_week", 1, 7),
        "injuries": [x for x in data.get("injuries", []) if x in lib.PAIN_AREAS],
        "memo": str(data.get("memo", "")).strip()[:200],
    }
    for key, choices in PROFILE_CHOICES.items():
        profile[key] = data.get(key) if data.get(key) in choices else None
    profile["split"] = data.get("split") if data.get("split") in splits.SPLIT_TYPES else None  # 비우면 주 운동 횟수로 자동
    old = database.get_profile(g.uid) or {}
    profile["excluded"] = [x for x in old.get("excluded", []) if x in lib.BY_ID]
    profile["prefs"] = old.get("prefs", {})
    profile["body"] = old.get("body") or {}
    profile["body_log"] = old.get("body_log") or []
    # 처음 사용 안내에서 고른 '조심해야 하는 부위'는 몸 상태 '조심'으로 옮긴다
    for area in profile.pop("injuries"):
        if area not in profile["body"]:
            profile["body"][area] = {"status": "조심", "note": "", "updated": date.today().isoformat()}
            profile["body_log"].append({"date": date.today().isoformat(), "area": area, "from": "괜찮음", "to": "조심", "note": "처음 입력"})
    # 예전 버전에서 저장된 injuries 도 같은 방식으로 옮긴다
    for area in old.get("injuries") or []:
        profile["body"].setdefault(area, {"status": "조심", "note": "", "updated": None})

    if not profile["height"] or not profile["weight"]:
        return jsonify(error="키와 몸무게를 입력해 주세요. 시작 무게를 추정하는 데 쓰여요."), 400
    database.save_profile(g.uid, profile)
    return jsonify(profile)


@app.post("/api/profile/body")
@login_required
def update_body():
    """내 몸 상태 바꾸기. {area, status: 괜찮음|조심|아픔, note?}

    바뀔 때마다 변경 기록(body_log)을 남긴다. '괜찮음'으로 바꾸면 그 부위 통증 때문에
    '별로예요'를 눌렀던 종목 목록을 함께 돌려줘서, 화면에서 다시 추천받을지 고를 수 있게 한다.
    """
    data = request.get_json(silent=True) or {}
    area, status = data.get("area"), data.get("status")
    if area not in lib.PAIN_AREAS or status not in lib.BODY_STATES:
        return jsonify(error="부위나 상태가 올바르지 않아요."), 400
    note = str(data.get("note") or "").strip()[:80]
    profile = database.get_profile(g.uid) or {}
    body = lib.body_status(profile)
    before = (body.get(area) or {}).get("status", "괜찮음")
    today = date.today().isoformat()
    if status == "괜찮음":
        body[area] = {"status": "괜찮음", "note": note, "updated": today}
    else:
        body[area] = {"status": status, "note": note, "updated": today}
    log = profile.get("body_log") or []
    if before != status or note != (profile.get("body", {}).get(area) or {}).get("note", ""):
        log.append({"date": today, "area": area, "from": before, "to": status, "note": note})
    profile["body"], profile["body_log"] = body, log[-30:]
    profile.pop("injuries", None)
    database.save_profile(g.uid, profile)
    released = []
    if status == "괜찮음":
        for ex_id, pr in (profile.get("prefs") or {}).items():
            a = pr.get("analysis") or {}
            if pr.get("pref") == "dislike" and a.get("category") == "통증·불편" and a.get("pain_area") == area and ex_id in lib.BY_ID:
                released.append(lib.BY_ID[ex_id]["name"])
    return jsonify(profile=profile, related=released)


@app.post("/api/profile/excluded")
@login_required
def update_excluded():
    """앞으로 추천하지 않을 종목 추가/해제. {name, on: true|false}"""
    data = request.get_json(silent=True) or {}
    ex = lib.find(data.get("name"))
    if not ex:
        return jsonify(error="종목을 찾지 못했어요."), 404
    profile = database.get_profile(g.uid) or {}
    excluded = [x for x in profile.get("excluded", []) if x != ex["id"]]
    if data.get("on", True):
        excluded.append(ex["id"])
    profile["excluded"] = excluded
    database.save_profile(g.uid, profile)
    return jsonify(profile)


@app.post("/api/profile/prefs")
@login_required
def update_pref():
    """운동 선호 저장. {name, pref: "like"|"dislike"|null, reason?}

    이유를 적었으면 AI(없으면 규칙)가 이유를 분석해 함께 저장하고, 루틴 추천에 쓴다.
    """
    data = request.get_json(silent=True) or {}
    ex = lib.find(data.get("name"))
    if not ex:
        return jsonify(error="종목을 찾지 못했어요."), 404
    profile = database.get_profile(g.uid) or {}
    prefs = profile.get("prefs", {})
    pref = data.get("pref")
    if pref not in ("like", "dislike"):
        prefs.pop(ex["id"], None)
    else:
        reason = str(data.get("reason") or "").strip()[:80]
        prefs[ex["id"]] = {
            "pref": pref,
            "reason": reason,
            "analysis": analyze_preference(ex, pref, reason) if reason else None,
            "updated_at": int(time.time() * 1000),
        }
    profile["prefs"] = prefs
    database.save_profile(g.uid, profile)
    return jsonify(profile)


# ------------------------------------------------------------- 운동 기록
@app.get("/api/logs")
@login_required
def get_logs():
    return jsonify(database.list_logs(g.uid))


@app.post("/api/logs")
@login_required
def create_log():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:40]
    if not name:
        return jsonify(error="종목 이름을 입력해 주세요."), 400

    ex = lib.find(name)
    if ex:
        name = ex["name"]  # '벤치' 처럼 별칭으로 적어도 정식 이름으로 저장
    part = ex["part"] if ex else (data.get("part") if data.get("part") in database.PARTS else lib.part_of(name))
    feel = data.get("feel") if data.get("feel") in ("쉬움", "적당", "힘듦") else "적당"
    when = str(data.get("date") or date.today().isoformat())
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", when) or when > date.today().isoformat():
        return jsonify(error="날짜가 올바르지 않아요."), 400
    try:
        # 세트별 기록이 있으면 그걸로 대표 무게·횟수·세트 수를 정한다 (가장 무거운 세트 기준)
        detail = [
            {"weight": float(s.get("weight") or 0), "reps": int(s.get("reps") or 0)}
            for s in (data.get("detail") or [])[:12]
            if isinstance(s, dict) and int(s.get("reps") or 0) > 0
        ] or None
        if detail:
            top = max(detail, key=lambda s: (s["weight"], s["reps"]))
            weight, reps, sets = top["weight"], top["reps"], len(detail)
        else:
            weight, reps, sets = float(data.get("weight") or 0), int(data.get("reps") or 0), int(data.get("sets") or 1)
    except (TypeError, ValueError):
        return jsonify(error="무게, 횟수, 세트는 숫자로 입력해 주세요."), 400
    record = {"name": name, "weight": weight, "reps": reps, "sets": sets, "detail": detail}
    pr = progress.check_pr(database.list_logs(g.uid), name, record)  # 저장 전에 지난 기록과 비교
    new_id = database.add_log(g.uid, date=when, name=name, part=part, weight=weight, reps=reps,
                              sets=sets, feel=feel, detail=detail)
    return jsonify(id=new_id, pr=pr), 201


@app.get("/api/progress")
@login_required
def get_progress():
    """성장 기록: 종목별 추정 1RM 추이, 최근 개인 최고 기록, 정체 종목, 쉬어 가는 주 권유"""
    return jsonify(progress.summary(database.list_logs(g.uid)))


@app.get("/api/split")
@login_required
def get_split():
    """주간 분할: 오늘 할 차례와 이번 주 계획 대비 실제"""
    logs, profile = database.list_logs(g.uid), database.get_profile(g.uid)
    return jsonify(today=splits.today(profile, logs), week=splits.week(profile, logs), types=splits.SPLIT_TYPES)


@app.delete("/api/logs/<int:log_id>")
@login_required
def remove_log(log_id):
    if not database.delete_log(g.uid, log_id):
        return jsonify(error="이미 삭제된 기록이에요."), 404
    return jsonify(ok=True)


@app.delete("/api/logs")
@login_required
def remove_all_logs():
    return jsonify(deleted=database.delete_all_logs(g.uid))


@app.get("/api/logs.csv")
@login_required
def export_logs():
    """내 운동 기록을 CSV 로 내려받기. 엑셀에서 한글이 깨지지 않게 BOM(utf-8-sig)을 붙인다."""
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(["날짜", "종목", "부위", "무게(kg)", "횟수", "세트", "체감", "세트별 기록", "추정 1RM(kg)"])
    for l in sorted(database.list_logs(g.uid), key=lambda l: (l["date"], l["createdAt"])):
        detail = " / ".join(f'{d["weight"]:g}kg×{d["reps"]}' for d in (l["detail"] or []))
        out.writerow([l["date"], l["name"], l["part"], f'{l["weight"]:g}', l["reps"], l["sets"], l["feel"],
                      detail, f'{progress.best_of(l)[0]:g}' if l["weight"] else ""])
    name = f"todayroutine_{date.today().isoformat()}.csv"
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ------------------------------------------------------------- 운동 끝 기록 (만족도 평가·실제 시간)
REVIEW_TAGS = ("좋았어요", "너무 힘들었어요", "너무 쉬웠어요", "시간이 부족했어요", "지루했어요", "기구가 붐볐어요")


def _minutes(value, hi):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return round(v, 1) if 0 < v <= hi else None


@app.get("/api/workouts")
@login_required
def get_workouts():
    workouts = database.list_workouts(g.uid)
    return jsonify(workouts=workouts, pace=progress.pace(workouts),
                   ratings=progress.rating_summary(workouts), tags=REVIEW_TAGS)


@app.post("/api/workouts")
@login_required
def create_workout():
    """루틴을 기록할 때 한 번: 예상 시간(한 배속 기준)과 실제 걸린 시간을 남긴다."""
    data = request.get_json(silent=True) or {}
    when = str(data.get("date") or date.today().isoformat())
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", when):
        return jsonify(error="날짜가 올바르지 않아요."), 400
    new_id = database.add_workout(g.uid, when, str(data.get("title", ""))[:60],
                                  _minutes(data.get("planned_minutes"), 300), _minutes(data.get("actual_minutes"), 300))
    return jsonify(id=new_id, pace=progress.pace(database.list_workouts(g.uid))), 201


@app.post("/api/workouts/<int:workout_id>/rating")
@login_required
def rate_workout(workout_id):
    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return jsonify(error="별점은 1~5 사이로 골라 주세요."), 400
    tags = [t for t in (data.get("tags") or []) if t in REVIEW_TAGS][:4]
    comment = str(data.get("comment", "")).strip()[:120]
    if not database.rate_workout(g.uid, workout_id, rating, tags, comment):
        return jsonify(error="평가할 운동을 찾지 못했어요."), 404
    return jsonify(ok=True)


# ------------------------------------------------------------- AI
@app.post("/api/routine")
@login_required
def routine():
    data = request.get_json(silent=True) or {}
    opt = {
        "time": int(data.get("time") or 45),
        "cond": data.get("cond") or "보통",
        "parts": [p for p in data.get("parts", []) if p in database.PARTS],
        "text": str(data.get("text", ""))[:500],
    }
    workouts = database.list_workouts(g.uid, limit=10)
    opt["review"] = progress.last_review(workouts)
    pace = progress.pace(workouts)
    token = ai_coach.PACE.set(pace)
    try:
        result = make_routine(opt, database.list_logs(g.uid), database.get_profile(g.uid))
    finally:
        ai_coach.PACE.reset(token)
    result["pace"] = pace
    return jsonify(result)


@app.post("/api/chat")
@login_required
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()[:500]
    if not message:
        return jsonify(error="질문을 입력해 주세요."), 400
    routine = [
        {
            "name": str(r.get("name", ""))[:40],
            "part": r.get("part"),
            "weight": float(r.get("weight") or 0),
            "reps": int(r.get("reps") or 0),
            "sets": int(r.get("sets") or 0),
            "note": str(r.get("note") or "")[:120],
        }
        for r in (data.get("routine") or [])[:10]
        if isinstance(r, dict) and r.get("name")
    ]
    history = [h for h in (data.get("history") or [])[-8:] if isinstance(h, dict)]
    opt = data.get("opt") if isinstance(data.get("opt"), dict) else None
    token = ai_coach.PACE.set(progress.pace(database.list_workouts(g.uid, limit=10)))
    try:
        return jsonify(coach_chat(message, history, routine, opt, database.list_logs(g.uid), database.get_profile(g.uid)))
    finally:
        ai_coach.PACE.reset(token)


@app.post("/api/feedback")
@login_required
def feedback():
    return jsonify(text=make_feedback(database.list_logs(g.uid), database.get_profile(g.uid)))


if __name__ == "__main__":
    # 내 컴퓨터에서 실행할 때만 쓰인다. 배포 서버(Replit)는 gunicorn 으로 wsgi.py 를 실행한다.
    # 같은 와이파이의 휴대폰으로 열어 보려면 .env 에 HOST=0.0.0.0 을 넣고 http://컴퓨터IP:5000 으로 접속
    # Replit 의 Run 버튼으로 실행하면(REPL_ID 가 있음) 미리보기 창에서 열리게 0.0.0.0 으로 열고, 디버그 모드는 끈다.
    on_replit = bool(os.getenv("REPL_ID"))
    app.run(debug=not on_replit, host=os.getenv("HOST") or ("0.0.0.0" if on_replit else "127.0.0.1"),
            port=int(os.getenv("PORT", "5000")))
