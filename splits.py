"""주간 분할 계획

'주 몇 회 운동'에 맞춰 분할을 정하고, 마지막으로 한 운동을 보고 오늘 할 차례를 고른다.
예) 주 4회 → 상체 / 하체 / 상체 / 하체. 어제 상체를 했다면 오늘은 하체.
"""
from datetime import date, timedelta

SPLITS = {
    "전신": [
        {"name": "전신 A", "parts": ["하체", "가슴", "등"]},
        {"name": "전신 B", "parts": ["하체", "어깨", "등", "팔"]},
    ],
    "상하체": [
        {"name": "상체", "parts": ["가슴", "등", "어깨", "팔"]},
        {"name": "하체", "parts": ["하체", "코어"]},
    ],
    "밀기·당기기·하체": [
        {"name": "밀기", "parts": ["가슴", "어깨", "팔"]},
        {"name": "당기기", "parts": ["등", "팔"]},
        {"name": "하체", "parts": ["하체", "코어"]},
    ],
    "부위별": [
        {"name": "가슴", "parts": ["가슴", "팔"]},
        {"name": "등", "parts": ["등", "팔"]},
        {"name": "하체", "parts": ["하체", "코어"]},
        {"name": "어깨", "parts": ["어깨", "코어"]},
    ],
}
SPLIT_TYPES = list(SPLITS)


def _jong(w):
    c = (w or " ")[-1]
    return (ord(c) - 0xAC00) % 28 if "가" <= c <= "힣" else 0


def _eul(w):
    return w + ("을" if _jong(w) else "를")


def _ro(w):
    j = _jong(w)
    return w + ("으로" if j and j != 8 else "로")


def default_type(days_per_week):
    d = int(days_per_week or 3)
    if d <= 2:
        return "전신"
    if d == 3:
        return "밀기·당기기·하체"
    if d == 4:
        return "상하체"
    return "부위별" if d == 5 else "밀기·당기기·하체"


def split_of(profile):
    profile = profile or {}
    t = profile.get("split") if profile.get("split") in SPLITS else default_type(profile.get("days_per_week"))
    return t, SPLITS[t]


def _match(days, parts):
    """기록된 부위와 가장 많이 겹치는 분할 날의 번호"""
    scores = [len(set(d["parts"]) & set(parts)) / len(d["parts"]) for d in days]
    best = max(scores)
    return scores.index(best) if best > 0 else None


def today(profile, logs, avoid_parts=()):
    """오늘 할 차례 {type, index, name, parts, reason}"""
    t, days = split_of(profile)
    by_date = {}
    for l in logs:
        by_date.setdefault(l["date"], set()).add(l["part"])
    last_idx, last_date = None, None
    for d in sorted(by_date, reverse=True):
        if d >= date.today().isoformat():
            continue  # 오늘 이미 한 운동은 '지난번'으로 치지 않는다
        idx = _match(days, by_date[d])
        if idx is not None:
            last_idx, last_date = idx, d
            break
    idx = 0 if last_idx is None else (last_idx + 1) % len(days)
    reason = f"지난번({last_date[5:].replace('-', '/')})에 {_eul(days[last_idx]['name'])} 해서 오늘은 {days[idx]['name']} 차례예요." if last_idx is not None else f"{t} 분할의 첫날이에요."
    # 지쳤다고 한 부위가 겹치면 다음 차례로 넘긴다
    for _ in range(len(days)):
        if not set(days[idx]["parts"]) & set(avoid_parts):
            break
        idx = (idx + 1) % len(days)
        reason = f"지친 부위를 피해서 {_ro(days[idx]['name'])} 넘겼어요."
    return {"type": t, "index": idx, "name": days[idx]["name"], "parts": days[idx]["parts"], "reason": reason}


def week(profile, logs):
    """이번 주(월~일) 계획 대비 실제: {planned, done:[{date, parts}]}"""
    start = date.today() - timedelta(days=date.today().weekday())
    days = {}
    for l in logs:
        if l["date"] >= start.isoformat():
            days.setdefault(l["date"], set()).add(l["part"])
    t, plan = split_of(profile)
    return {
        "type": t,
        "plan": plan,
        "planned": int((profile or {}).get("days_per_week") or 3),
        "start": start.isoformat(),
        "done": [{"date": d, "parts": sorted(p)} for d, p in sorted(days.items())],
    }
