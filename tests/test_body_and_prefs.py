"""내 몸 상태, 운동 선호, 상황 문장 감지"""
import database
import exercise_library as lib
from ai_coach import _rule_analysis


def in_pool(ex_id):
    return ex_id in {e["id"] for e in lib.candidates(database.get_profile(1))}


def test_body_status_changes_recommendation(user):
    user.post("/api/profile/body", json={"area": "허리", "status": "조심"})
    assert in_pool("romanian_deadlift")           # 조심: 후보에는 남는다
    user.post("/api/profile/body", json={"area": "허리", "status": "아픔", "note": "디스크"})
    assert not in_pool("romanian_deadlift")       # 아픔: 뺀다
    r = user.post("/api/profile/body", json={"area": "허리", "status": "괜찮음"}).json
    assert in_pool("romanian_deadlift")
    assert [l["to"] for l in r["profile"]["body_log"]] == ["조심", "아픔", "괜찮음"]


def test_body_invalid_area(user):
    assert user.post("/api/profile/body", json={"area": "골반", "status": "아픔"}).status_code == 400


def test_profile_save_keeps_body_and_prefs(user):
    user.post("/api/profile/body", json={"area": "무릎", "status": "아픔"})
    user.post("/api/profile/prefs", json={"name": "풀업", "pref": "like"})
    p = user.put("/api/profile", json={"height": 180, "weight": 75}).json
    assert p["body"]["무릎"]["status"] == "아픔" and "pull_up" in p["prefs"]


def test_pain_dislike_excludes_and_releases(user):
    user.post("/api/profile/prefs", json={"name": "바벨 로우", "pref": "dislike", "reason": "허리가 아파요"})
    assert not in_pool("barbell_row")
    r = user.post("/api/profile/body", json={"area": "허리", "status": "괜찮음"}).json
    assert r["related"] == ["바벨 로우"]          # 다시 추천받을지 물어볼 종목


def test_liked_exercise_ignores_level(user):
    assert not in_pool("pull_up")                 # 초급에게 풀업(숙련자용)은 기본적으로 빠짐
    user.post("/api/profile/prefs", json={"name": "풀업", "pref": "like"})
    assert in_pool("pull_up")


def test_rule_reason_analysis():
    ex = lib.find("바벨 슈러그")
    assert _rule_analysis(ex, "dislike", "목이 결려요")["category"] == "통증·불편"
    assert _rule_analysis(ex, "dislike", "지루해요")["category"] == "지루함"
    assert _rule_analysis(ex, "like", "등이 넓어지는 느낌")["category"] == "효과를 느낌"


def test_pain_and_sore_detection():
    assert lib.pains_in_text("발목이 좀 아파요") == ["발목"]   # '목'으로 잘못 잡지 않는다
    assert lib.pains_in_text("목이 결려요") == ["목"]
    assert lib.sore_parts_in_text("어제 하체 해서 다리가 뻐근해요") == ["하체"]
    assert lib.areas_in_text("후면 어깨는 안 하나요?")[0]["area"] == "어깨 뒤"
