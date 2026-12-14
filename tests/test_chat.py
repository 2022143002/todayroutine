"""코치 챗봇 (AI 없이 기본 규칙으로 답하는 경우 + AI 제안 검증)"""
ROUTINE = [
    {"name": "오버헤드 프레스", "part": "어깨", "weight": 30, "reps": 8, "sets": 4, "note": "지난번 기록 기준"},
    {"name": "덤벨 숄더프레스", "part": "어깨", "weight": 12, "reps": 10, "sets": 3},
    {"name": "사이드 레터럴 레이즈", "part": "어깨", "weight": 5, "reps": 15, "sets": 3},
]
OPT = {"time": 45, "cond": "보통", "parts": ["어깨"], "text": ""}


def ask(c, q, routine=ROUTINE):
    return c.post("/api/chat", json={"message": q, "routine": routine, "history": [], "opt": OPT}).json


def types(r):
    return [a["type"] for a in r["actions"]]


def test_spot_taken(user):
    r = ask(user, "사이드 레터럴 레이즈 자리가 없어요")
    assert types(r) == ["replace", "move_last"]


def test_no_equipment(user):
    r = ask(user, "우리 헬스장에는 사이드 레터럴 레이즈 기구가 없어")
    assert "exclude" in types(r) and "move_last" not in types(r)


def test_missing_area(user):
    r = ask(user, "후면 어깨는 안 하나요?")
    assert r["actions"][0]["type"] == "add"
    assert r["actions"][0]["exercise"]["area"] == "어깨 뒤"


def test_area_already_covered(user):
    r = ask(user, "옆 어깨는요? 안 해요?")
    assert "사이드 레터럴 레이즈" in r["reply"] and r["actions"] == []


def test_why_question(user):
    r = ask(user, "오버헤드 프레스 왜 하는 거예요")
    assert "전면 삼각근" in r["reply"] and r["actions"] == []


def test_pain_removes(user):
    r = ask(user, "오버헤드 프레스 하는데 어깨가 아파요")
    assert types(r) == ["remove"]


def test_ai_actions_are_validated(user, fake_ai):
    fake_ai({"reply": "후면 어깨를 넣을게요!", "actions": [
        {"type": "add", "to_id": "face_pull"},
        {"type": "add", "to_id": "face_pull"},          # 중복
        {"type": "add", "to_id": "overhead_press"},     # 이미 루틴에 있음
        {"type": "replace", "target": "없는 종목", "to_id": "pec_deck"},
        {"type": "hack", "target": "x"},
    ]})
    r = ask(user, "후면 어깨는 안 하나요?")
    assert r["source"] == "ai" and "!" not in r["reply"]
    assert [(a["type"], a["exercise"]["name"]) for a in r["actions"]] == [("add", "페이스풀")]
