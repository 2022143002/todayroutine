"""운동 정보(data/exercises.json)를 읽고, 사용자에게 맞는 종목을 고르는 도우미

AI에게 아무 종목이나 지어내게 하지 않고, 이 파일에 정리된 종목 중에서만 고르게 한다.
종목을 추가하고 싶으면 data/exercises.json 에 같은 형식으로 한 덩어리를 추가하면 된다.
"""
import json
import re
from pathlib import Path

DATA_PATH = Path(__file__).parent / "data" / "exercises.json"

with open(DATA_PATH, encoding="utf-8") as f:
    EXERCISES = json.load(f)["exercises"]

BY_ID = {e["id"]: e for e in EXERCISES}

# 이름/별칭으로 찾기 위한 색인 (띄어쓰기 무시)
_INDEX = {}
for _e in EXERCISES:
    for _n in [_e["name"], *_e["aliases"]]:
        _INDEX[_n.replace(" ", "")] = _e

# 프로필의 '운동 장소'별로 쓸 수 있는 장비
EQUIPMENT_BY_PLACE = {
    "헬스장": {"바벨", "덤벨", "머신", "케이블", "맨몸", "케틀벨", "스미스머신"},
    "홈짐": {"덤벨", "맨몸", "케틀벨"},
    "맨몸": {"맨몸"},
}
# 숙련자용(3) 종목은 중급부터. 바벨 기본 종목(2)은 입문자도 가벼운 무게로 배우는 게 좋아서 허용
MAX_LEVEL = {"입문": 2, "초급": 2, "중급": 3}
PAIN_AREAS = ["어깨", "허리", "고관절", "무릎", "발목", "손목", "팔꿈치", "목"]


def find(name):
    """종목 이름(또는 별칭)으로 운동 정보를 찾는다. 없으면 None"""
    if not name:
        return None
    return _INDEX.get(str(name).replace(" ", ""))


def part_of(name):
    ex = find(name)
    if ex:
        return ex["part"]
    rules = [
        ("가슴", r"벤치|체스트|가슴|플라이|딥스|푸시업"),
        ("등", r"풀다운|로우|풀업|턱걸이|데드|등"),
        ("하체", r"스쿼트|레그|런지|하체|힙|카프"),
        ("어깨", r"숄더|어깨|레터럴|오버헤드 프레스|델트|페이스"),
        ("팔", r"컬|트라이|푸시다운|팔"),
        ("코어", r"플랭크|크런치|복근|코어|레그레이즈"),
    ]
    for part, pattern in rules:
        if re.search(pattern, name):
            return part
    return "기타"


def pains_in_text(text):
    """'어깨가 좀 아파요' 같은 문장에서 아픈 부위를 찾는다."""
    if not text:
        return []
    found = []
    for area in PAIN_AREAS:
        if re.search(_area_re(area) + r".{0,8}(아프|아파|통증|불편|뻐근|결리|결려|저려|저림|시큰|다쳤|부상|안 좋)", text):
            found.append(area)
    return found


def _area_re(area):
    """'목'이 '손목'·'발목' 안에서 잘못 잡히지 않게"""
    return r"(?<![손발])목" if area == "목" else re.escape(area)


# 근육통·피로 표현 → 운동 부위
BODY_WORDS = {
    "하체": ["하체", "다리", "허벅지", "엉덩이", "종아리", "햄스트링"],
    "가슴": ["가슴"],
    "등": ["등", "광배"],
    "어깨": ["어깨"],
    "팔": ["팔", "이두", "삼두", "팔뚝"],
    "코어": ["복근", "코어", "뱃살", "배가"],
}
SORE = r"(아프|아파|통증|불편|뻐근|결리|땡기|땡겨|당기|알이 배|알배|근육통|피곤|무거)"


def sore_parts_in_text(text):
    """'다리가 뻐근해요', '어제 하체 했어요' 같은 문장에서 오늘 쉬어야 할 부위를 찾는다."""
    if not text:
        return []
    found = []
    for part, words in BODY_WORDS.items():
        for w in words:
            if re.search(w + r".{0,8}" + SORE, text) or re.search(r"(어제|그제|전날).{0,6}" + w + r".{0,6}(했|하고|해서|조졌|운동)", text):
                found.append(part)
                break
    return found


def estimate_start_weight(ex, profile):
    """기록이 없는 종목의 시작 무게를 몸무게·성별·경력으로 추정한다."""
    if not ex or not ex["start_ratio"] or not profile:
        return 0
    body = float(profile.get("weight") or 65)
    level_mult = {"입문": 1.0, "초급": 1.3, "중급": 1.7}.get(profile.get("experience"), 1.0)
    sex_mult = 0.6 if profile.get("sex") == "여" else 1.0
    age = int(profile.get("age") or 25)
    age_mult = 0.85 if age >= 50 else 1.0
    w = body * ex["start_ratio"] * level_mult * sex_mult * age_mult
    step = ex["increment"] or 1
    w = round(w / step) * step
    if ex["equipment"] == "바벨":
        w = max(w, 20)  # 빈 봉 무게
    return round(max(w, step), 1)


def candidates(profile, avoid_pains=()):
    """프로필(장소, 경력, 부상 부위)과 오늘 아픈 부위를 고려해 추천 가능한 종목만 남긴다."""
    profile = profile or {}
    allowed_eq = EQUIPMENT_BY_PLACE.get(profile.get("place"), EQUIPMENT_BY_PLACE["헬스장"])
    max_level = MAX_LEVEL.get(profile.get("experience"), 2)
    pains = pain_areas(profile) | set(avoid_pains)  # '아픔' 부위만 막고, '조심' 부위는 순서만 뒤로
    excluded = set(profile.get("excluded") or [])  # 내 헬스장에 없는 기구 등 사용자가 뺀 종목
    # 통증 때문에 '별로예요'를 누른 종목도 뺀다 (다른 이유의 비선호는 후보에 남기고 순서만 뒤로)
    for ex_id, p in (profile.get("prefs") or {}).items():
        if p.get("pref") == "dislike" and (p.get("analysis") or {}).get("category") == "통증·불편":
            excluded.add(ex_id)
    result = []
    for ex in EXERCISES:
        if ex["id"] in excluded:
            continue
        if ex["equipment"] not in allowed_eq:
            continue
        liked = ((profile.get("prefs") or {}).get(ex["id"]) or {}).get("pref") == "like"
        if ex["level"] > max_level and not liked:  # 좋아요를 누른 종목은 난이도와 관계없이 후보에 둔다
            continue
        if pains & set(ex["avoid_if_pain"]):
            continue
        result.append(ex)
    return result


def similar(ex, pool, exclude_ids=(), prefs=None):
    """대신 할 종목 찾기: 지정된 대체 종목 → 같은 세부 부위 → 같은 부위 순서로, 종류(복합/고립)가 같은 것 우선"""
    ok = [e for e in pool if e["id"] != ex["id"] and e["id"] not in exclude_ids]
    by_id = {e["id"]: e for e in ok}
    ordered = [by_id[a] for a in ex["alternatives"] if a in by_id]
    same_area = [e for e in ok if e["area"] == ex["area"] and e not in ordered]
    same_part = [e for e in ok if e["part"] == ex["part"] and e not in ordered and e not in same_area]
    prefs = prefs or {}
    rank = lambda e: {"like": 0, "dislike": 2}.get((prefs.get(e["id"]) or {}).get("pref"), 1)
    key = lambda e: (rank(e), e["type"] != ex["type"], e["level"])
    ordered.sort(key=rank)  # 지정된 대체 종목 안에서도 좋아요 → 보통 → 별로예요
    return ordered + sorted(same_area, key=key) + sorted(same_part, key=key)


BODY_STATES = ("괜찮음", "조심", "아픔")


def body_status(profile):
    """내 몸 상태 {부위: {"status", "note", "updated"}}. 예전 '조심해야 하는 부위'(injuries)는 '조심'으로 본다."""
    profile = profile or {}
    body = {a: v for a, v in (profile.get("body") or {}).items() if a in PAIN_AREAS}  # 목록에서 빠진 부위는 무시
    for area in profile.get("injuries") or []:
        body.setdefault(area, {"status": "조심", "note": "", "updated": None})
    return body


def pain_areas(profile):
    """'아픔' 부위: 이 부위에 부담 주는 종목은 추천하지 않는다."""
    return {a for a, v in body_status(profile).items() if v.get("status") == "아픔"}


def caution_areas(profile):
    """'조심' 부위 + '별로예요' 이유가 통증이었던 부위 (지금 '괜찮음'으로 바꾼 부위는 뺀다)

    이 부위에 부담 주는 종목은 빼지는 않고 순서를 뒤로 미루며, AI에게 가볍게 하라고 알린다.
    """
    body = body_status(profile)
    areas = {a for a, v in body.items() if v.get("status") == "조심"}
    for p in ((profile or {}).get("prefs") or {}).values():
        a = p.get("analysis") or {}
        if p.get("pref") == "dislike" and a.get("category") == "통증·불편" and a.get("pain_area"):
            if (body.get(a["pain_area"]) or {}).get("status") != "괜찮음":
                areas.add(a["pain_area"])
    return areas - pain_areas(profile)


def body_text(profile):
    """프롬프트용 몸 상태 요약. 예) 허리: 아픔(10/12 기록, '오래 앉으면 뻐근'), 무릎: 조심"""
    items = []
    for area, v in body_status(profile).items():
        if v.get("status") in ("조심", "아픔"):
            when = f'{v["updated"][5:].replace("-", "/")} 기록' if v.get("updated") else ""
            extra = ", ".join(x for x in [when, f"'{v['note']}'" if v.get("note") else ""] if x)
            items.append(f'{area}: {v["status"]}' + (f"({extra})" if extra else ""))
    return ", ".join(items) or "특별히 아픈 곳 없음"


# 질문에 나오는 세부 부위 표현 → (부위, exercises.json 의 area)
AREA_WORDS = [
    (r"후면|리어|어깨 ?뒤|뒷 ?어깨|뒤쪽 ?어깨|후삼", "어깨", "어깨 뒤"),
    (r"측면|사이드|옆 ?어깨|어깨 ?옆|측삼", "어깨", "어깨 옆"),
    (r"전면|앞 ?어깨|어깨 ?앞|전삼", "어깨", "어깨 앞"),
    (r"윗 ?가슴|상부 ?가슴|가슴 ?위", "가슴", "윗가슴"),
    (r"아랫 ?가슴|하부 ?가슴|가슴 ?아래", "가슴", "아랫가슴"),
    (r"가슴 ?안쪽|안쪽 ?가슴|가슴 ?골", "가슴", "가슴 안쪽"),
    (r"광배|등 ?넓|넓은 ?등", "등", "등 넓이"),
    (r"등 ?두께|두꺼운 ?등|능형", "등", "등 두께"),
    (r"승모", "등", "승모근"),
    (r"척추 ?기립|허리 ?근육|허리 ?운동", "등", "허리"),
    (r"햄스트링|햄스|허벅지 ?뒤|뒷벅지", "하체", "허벅지 뒤"),
    (r"허벅지 ?앞|대퇴 ?사두|앞벅지", "하체", "허벅지 앞"),
    (r"중둔근|엉덩이 ?옆|골반 ?옆", "하체", "엉덩이 옆"),
    (r"엉덩이|둔근|힙", "하체", "엉덩이"),
    (r"내전근|허벅지 ?안쪽", "하체", "허벅지 안쪽"),
    (r"종아리|카프", "하체", "종아리"),
    (r"이두|알통", "팔", "이두"),
    (r"삼두|팔 ?뒤", "팔", "삼두"),
    (r"전완|팔뚝|악력", "팔", "전완"),
    (r"아랫배|하복부", "코어", "아랫배"),
    (r"윗배|상복부", "코어", "윗배"),
    (r"옆구리|복사근", "코어", "옆구리"),
    (r"복근|코어|뱃살|복부", "코어", None),
    (r"가슴", "가슴", None),
    (r"등 ?운동|등은|등도|등을|^등", "등", None),
    (r"하체|다리|허벅지", "하체", None),
    (r"어깨", "어깨", None),
    (r"팔 ?운동|팔은|팔도|팔을", "팔", None),
]


def areas_in_text(text):
    """'후면 어깨는 안 하나요?' → [{"part": "어깨", "area": "어깨 뒤"}]  (구체적인 표현이 먼저 잡히면 넓은 표현은 생략)"""
    found = []
    for pattern, part, area in AREA_WORDS:
        if re.search(pattern, text or ""):
            if area is None and any(f["part"] == part for f in found):
                continue
            found.append({"part": part, "area": area})
    return found


def exercises_in_text(text):
    """질문에 나온 종목들 (긴 이름부터 찾아서 '벤치'가 '인클라인 벤치프레스' 안에서 따로 잡히지 않게)"""
    msg = (text or "").replace(" ", "")
    names = sorted(_INDEX.keys(), key=len, reverse=True)
    found, used = [], msg
    for n in names:
        if len(n) >= 2 and n in used:
            ex = _INDEX[n]
            if ex not in found:
                found.append(ex)
            used = used.replace(n, "|")
    return found
