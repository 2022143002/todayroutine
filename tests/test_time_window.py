"""예상 시간이 가용 시간의 75~100% 안에 들어오는지 (가용 시간은 절대 넘지 않음)"""
import pytest

import ai_coach
from conftest import PROFILE

CASES = [
    (place, exp, parts, cond, t)
    for place, exp in [("헬스장", "초급"), ("헬스장", "입문"), ("홈짐", "입문"), ("맨몸", "중급")]
    for parts in ([], ["어깨"], ["팔"], ["코어"], ["가슴", "등"], ["하체"])
    for cond in ("보통", "피곤함")
    for t in (30, 45, 60, 90)
]


@pytest.mark.parametrize("place,exp,parts,cond,minutes", CASES)
def test_rule_routine_fits(user, place, exp, parts, cond, minutes):
    user.put("/api/profile", json={**PROFILE, "place": place, "experience": exp})
    r = user.post("/api/routine", json={"time": minutes, "cond": cond, "parts": parts, "text": ""}).json
    total = ai_coach.total_minutes(r["exercises"])
    assert minutes * 0.75 <= total <= minutes, (total, [e["name"] for e in r["exercises"]])


def test_ai_routine_too_short_is_filled(user, fake_ai):
    fake_ai({"situation_reply": "s", "reason": "r", "warmup": "w", "cautions": [],
             "exercises": [{"id": "overhead_press", "sets": 3, "reps": 8, "rest": 90},
                           {"id": "lateral_raise", "sets": 3, "reps": 12, "rest": 60}]})
    r = user.post("/api/routine", json={"time": 60, "cond": "보통", "parts": ["어깨"], "text": ""}).json
    assert r["source"] == "ai"
    assert 45 <= ai_coach.total_minutes(r["exercises"]) <= 60


def test_ai_routine_too_long_is_trimmed(user, fake_ai):
    ids = ["overhead_press", "dumbbell_shoulder_press", "lateral_raise", "face_pull", "rear_delt_fly", "front_raise"]
    fake_ai({"situation_reply": "s", "reason": "r", "warmup": "w", "cautions": [],
             "exercises": [{"id": i, "sets": 5, "reps": 10, "rest": 180} for i in ids]})
    r = user.post("/api/routine", json={"time": 45, "cond": "보통", "parts": ["어깨"], "text": ""}).json
    assert ai_coach.total_minutes(r["exercises"]) <= 45


def test_ai_unknown_exercises_are_dropped(user, fake_ai):
    fake_ai({"situation_reply": "s", "reason": "r", "warmup": "w", "cautions": [],
             "exercises": [{"id": "made_up"}, {"id": "bench_press", "reps": "8-10"}, {"id": "bench_press"},
                           {"id": "pec_deck", "weight": "25kg"}]})
    r = user.post("/api/routine", json={"time": 45, "cond": "보통", "parts": ["가슴"], "text": ""}).json
    names = [e["name"] for e in r["exercises"]]
    assert "made_up" not in names and names.count("벤치프레스") == 1
