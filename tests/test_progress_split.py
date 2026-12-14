"""성장 기록(1RM·PR·정체)과 주간 분할"""
from datetime import date, timedelta

import progress

D = lambda n: (date.today() - timedelta(days=n)).isoformat()


def test_e1rm():
    assert progress.e1rm(100, 1) == 100
    assert progress.e1rm(60, 10) == 80.0
    assert progress.e1rm(0, 10) == 0


def test_pr_with_set_detail(user):
    user.post("/api/logs", json={"name": "벤치프레스", "weight": 50, "reps": 10, "sets": 3, "date": D(3)})
    r = user.post("/api/logs", json={"name": "벤치프레스", "date": D(0),
                                     "detail": [{"weight": 50, "reps": 10}, {"weight": 55, "reps": 8}]}).json
    assert r["pr"] and r["pr"]["weight"] == 55
    log = user.get("/api/logs").json[0]
    assert (log["weight"], log["reps"], log["sets"]) == (55, 8, 2)   # 대표값은 가장 무거운 세트
    weaker = user.post("/api/logs", json={"name": "벤치프레스", "weight": 40, "reps": 10, "sets": 3}).json
    assert weaker["pr"] is None


def test_first_time_is_not_pr(user):
    assert user.post("/api/logs", json={"name": "스쿼트", "weight": 60, "reps": 5, "sets": 3}).json["pr"] is None


def test_plateau(user):
    for i, (w, feel) in enumerate([(60, "적당"), (60, "힘듦"), (57.5, "힘듦"), (60, "힘듦")]):
        user.post("/api/logs", json={"name": "오버헤드 프레스", "weight": w, "reps": 5, "sets": 3,
                                     "feel": feel, "date": D(10 - i * 2)})
    p = user.get("/api/progress").json["plateaus"]
    assert p and p[0]["name"] == "오버헤드 프레스" and p[0]["hard"]


def test_split_rotation(user):
    s = user.get("/api/split").json["today"]
    assert s["type"] == "상하체" and s["name"] == "상체"       # 주 4회 → 상하체, 첫날은 상체
    user.post("/api/logs", json={"name": "벤치프레스", "weight": 50, "reps": 10, "sets": 3, "date": D(1)})
    assert user.get("/api/split").json["today"]["name"] == "하체"
    r = user.post("/api/routine", json={"time": 45, "cond": "보통", "parts": [], "text": ""}).json
    assert {e["part"] for e in r["exercises"]} <= {"하체", "코어"}  # 부위를 안 고르면 분할 차례대로


def test_split_skips_sore_part(user):
    user.post("/api/logs", json={"name": "벤치프레스", "weight": 50, "reps": 10, "sets": 3, "date": D(1)})
    r = user.post("/api/routine", json={"time": 45, "cond": "보통", "parts": [], "text": "다리가 뻐근해요"}).json
    assert "하체" not in {e["part"] for e in r["exercises"]}


# ---------------------------------------------------------------- 운동 끝 기록: 실제 시간·만족도·CSV·AI 횟수
import json  # noqa: E402

import ai_coach  # noqa: E402
from conftest import make_user  # noqa: E402


def test_pace_median_and_limits():
    W = lambda p, a: {"planned_minutes": p, "actual_minutes": a}
    assert progress.pace([]) == 1.0
    assert progress.pace([W(40, 60)]) == 1.0                       # 기록 1개로는 판단하지 않음
    assert progress.pace([W(40, 48), W(40, 52), W(40, 200)]) == 1.3  # 중앙값, 이상한 값은 1.6 으로 자름
    assert progress.pace([W(40, 20), W(40, 20)]) == 0.6
    assert progress.pace([W(5, 30), W(40, 3), W(40, 44), W(40, 44)]) == 1.1  # 너무 짧은 기록은 제외


def test_workout_rating_flow(user):
    wid = user.post("/api/workouts", json={"title": "가슴 4종목", "planned_minutes": 40, "actual_minutes": 50}).json["id"]
    assert user.post(f"/api/workouts/{wid}/rating", json={"rating": 9}).status_code == 400
    r = user.post(f"/api/workouts/{wid}/rating", json={"rating": 2, "tags": ["너무 힘들었어요", "없는 태그"], "comment": "다리가 풀림"})
    assert r.status_code == 200
    data = user.get("/api/workouts").json
    assert data["workouts"][0]["tags"] == ["너무 힘들었어요"]
    assert data["ratings"]["average"] == 2
    # 다른 회원은 내 운동을 평가할 수 없다
    other = make_user("other1")
    assert other.post(f"/api/workouts/{wid}/rating", json={"rating": 5}).status_code == 404


def test_hard_review_lowers_weight(user):
    user.post("/api/logs", json={"name": "벤치프레스", "weight": 60, "reps": 8, "sets": 3, "feel": "적당", "date": D(3)})
    base = user.post("/api/routine", json={"time": 45, "parts": ["가슴"]}).json
    bench = lambda r: next(e for e in r["exercises"] if e["name"] == "벤치프레스")
    wid = user.post("/api/workouts", json={"title": "가슴"}).json["id"]
    user.post(f"/api/workouts/{wid}/rating", json={"rating": 2, "tags": ["너무 힘들었어요"]})
    after = user.post("/api/routine", json={"time": 45, "parts": ["가슴"]}).json
    assert bench(after)["weight"] < bench(base)["weight"]
    assert "힘들었다고" in after["situation_reply"]


def test_review_and_pace_go_into_ai_prompt(user, fake_ai):
    for p, a in ((40, 52), (40, 52)):
        user.post("/api/workouts", json={"planned_minutes": p, "actual_minutes": a})
    wid = user.post("/api/workouts", json={"title": "등 4종목"}).json["id"]
    user.post(f"/api/workouts/{wid}/rating", json={"rating": 4, "tags": ["시간이 부족했어요"], "comment": "로우 대기"})
    fake_ai({"exercises": []})
    r = user.post("/api/routine", json={"time": 60}).json
    prompt = fake_ai.prompts[-1]
    assert "시간이 부족했어요" in prompt and "로우 대기" in prompt and "1.30배" in prompt
    assert r["pace"] == 1.3


def test_slow_pace_fits_fewer_exercises(user):
    fast = user.post("/api/routine", json={"time": 60, "parts": ["등"]}).json
    for _ in range(3):
        user.post("/api/workouts", json={"planned_minutes": 40, "actual_minutes": 60})
    slow = user.post("/api/routine", json={"time": 60, "parts": ["등"]}).json
    assert slow["pace"] == 1.5
    token = ai_coach.PACE.set(1.5)
    try:
        total = ai_coach.total_minutes(slow["exercises"])
    finally:
        ai_coach.PACE.reset(token)
    assert 45 <= total <= 60  # 내 속도로 계산해도 가용 시간 75~100%
    assert sum(e["sets"] for e in slow["exercises"]) < sum(e["sets"] for e in fast["exercises"])


def test_csv_export_only_mine(user):
    user.post("/api/logs", json={"name": "벤치프레스", "date": D(1), "detail": [{"weight": 50, "reps": 10}, {"weight": 52.5, "reps": 8}]})
    make_user("other2").post("/api/logs", json={"name": "스쿼트", "weight": 100, "reps": 5, "sets": 3})
    r = user.get("/api/logs.csv")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    text = r.data.decode("utf-8")
    assert text.startswith("﻿날짜,종목")
    assert "50kg×10 / 52.5kg×8" in text and "스쿼트" not in text


def test_ai_daily_limit(user, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("AI_DAILY_LIMIT", "2")

    def ask(prompt, **kw):  # 진짜 ask_ai 처럼 먼저 횟수 검사를 한다
        blocked = ai_coach.AI_GATE()
        return (None, blocked) if blocked else (json.dumps({"exercises": []}), None)
    monkeypatch.setattr(ai_coach, "ask_ai", ask)
    for _ in range(2):
        assert "AI 사용 횟수" not in user.post("/api/routine", json={"time": 45}).json.get("message", "")
    r = user.post("/api/routine", json={"time": 45}).json
    assert r["source"] == "rule" and "AI 사용 횟수(2회)" in r["message"]
    assert user.get("/api/auth/me").json["ai"] == {"used": 2, "limit": 2, "left": 0}
    # 다른 회원은 따로 센다
    assert "AI 사용 횟수" not in make_user("other3").post("/api/routine", json={"time": 45}).json.get("message", "")


def test_ai_site_total_limit(user, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("AI_DAILY_TOTAL", "1")

    def ask(prompt, **kw):
        blocked = ai_coach.AI_GATE()
        return (None, blocked) if blocked else ("{}", None)
    monkeypatch.setattr(ai_coach, "ask_ai", ask)
    user.post("/api/routine", json={"time": 45})
    r = make_user("other4").post("/api/routine", json={"time": 45}).json
    assert "사이트 전체" in r["message"]


def test_ai_not_counted_without_key(user, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    assert ai_coach.AI_GATE is not None
    user.get("/api/auth/me")
    with __import__("app").app.test_request_context():
        from flask import g
        g.uid = 1
        assert ai_coach.AI_GATE() is None
    assert user.get("/api/auth/me").json["ai"]["used"] == 0
