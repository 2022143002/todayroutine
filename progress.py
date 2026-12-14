"""성장 기록: 추정 1RM, 개인 최고 기록(PR), 정체 종목, 쉬어 가는 주(디로드) 판단

추정 1RM(한 번에 들 수 있는 최대 무게)은 Epley 공식을 쓴다: 무게 × (1 + 횟수 / 30)
맨몸 운동(무게 0)은 1RM 대신 횟수로 비교한다.
"""
from datetime import date, timedelta


def e1rm(weight, reps):
    weight, reps = float(weight or 0), int(reps or 0)
    if weight <= 0 or reps <= 0:
        return 0.0
    if reps == 1:
        return weight
    return round(weight * (1 + min(reps, 15) / 30), 1)  # 15회 넘으면 공식이 부정확해서 15회로 자른다


def sets_of(log):
    """기록 하나의 세트 목록. 세트별 기록이 없으면 '무게 × 횟수'를 세트 수만큼 반복"""
    detail = log.get("detail") or []
    if detail:
        return [(float(s.get("weight") or 0), int(s.get("reps") or 0)) for s in detail]
    return [(float(log.get("weight") or 0), int(log.get("reps") or 0))] * max(1, int(log.get("sets") or 1))


def best_of(log):
    """이 기록에서 가장 좋은 세트의 (추정 1RM, 무게, 횟수). 맨몸이면 1RM 자리에 횟수"""
    best = (0.0, 0.0, 0)
    for w, r in sets_of(log):
        score = e1rm(w, r) if w > 0 else float(r)
        if score > best[0]:
            best = (score, w, r)
    return best


def series(logs):
    """종목별 날짜순 성장 기록 {종목: [{date, e1rm, weight, reps, bodyweight}]}  (하루에 여러 번이면 가장 좋은 기록)"""
    by_ex = {}
    for l in sorted(logs, key=lambda x: (x["date"], x.get("createdAt", 0))):
        score, w, r = best_of(l)
        day = by_ex.setdefault(l["name"], {})
        if l["date"] not in day or score > day[l["date"]]["e1rm"]:
            day[l["date"]] = {"date": l["date"], "e1rm": score, "weight": w, "reps": r, "bodyweight": w <= 0}
    return {name: list(days.values()) for name, days in by_ex.items()}


def check_pr(logs, name, new_log):
    """새 기록이 이 종목의 개인 최고 기록인지. 처음 하는 종목은 PR로 치지 않는다."""
    before = [best_of(l)[0] for l in logs if l["name"] == name]
    if not before:
        return None
    score, w, r = best_of(new_log)
    if score > max(before):
        return {"name": name, "e1rm": score, "prev": max(before), "weight": w, "reps": r, "bodyweight": w <= 0}
    return None


def recent_prs(logs, days=30):
    """최근 n일 안에 세운 개인 최고 기록"""
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    out = []
    for name, pts in series(logs).items():
        best = 0
        for p in pts:
            if p["e1rm"] > best:
                if best > 0 and p["date"] >= since:
                    out.append({"name": name, **p, "prev": best})
                best = p["e1rm"]
    return sorted(out, key=lambda x: x["date"], reverse=True)


def plateaus(logs, sessions=3):
    """최근 n번 연속으로 추정 1RM이 늘지 않은 종목 (마지막 체감이 '힘듦'이면 더 확실한 정체)"""
    out = []
    for name, pts in series(logs).items():
        if len(pts) < sessions + 1:
            continue
        recent = pts[-sessions:]
        before_best = max(p["e1rm"] for p in pts[:-sessions])
        if all(p["e1rm"] <= before_best for p in recent):
            last = [l for l in logs if l["name"] == name]
            last.sort(key=lambda l: (l["date"], l.get("createdAt", 0)))
            out.append({"name": name, "sessions": sessions, "best": before_best,
                        "hard": last[-1].get("feel") == "힘듦"})
    return out


def deload_advice(logs, days=14):
    """최근 2주 기록 중 '힘듦'이 60% 이상이고 운동한 날이 6일 이상이면 쉬어 가는 주를 권한다."""
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    recent = [l for l in logs if l["date"] >= since]
    if len({l["date"] for l in recent}) < 6:
        return None
    hard = sum(1 for l in recent if l.get("feel") == "힘듦")
    ratio = hard / len(recent)
    if ratio >= 0.6:
        return {"ratio": round(ratio, 2), "message": f"최근 2주 기록의 {round(ratio * 100)}%가 '힘듦'이에요. 이번 주는 무게를 10~20% 낮추고 세트를 줄여 회복하는 주로 보내는 걸 권해요."}
    return None


def summary(logs):
    s = series(logs)
    return {
        "series": s,
        "prs": recent_prs(logs),
        "plateaus": plateaus(logs),
        "deload": deload_advice(logs),
    }


# ================================================================ 운동 끝 기록: 실제 시간과 만족도
def pace(workouts, recent=5):
    """운동 속도 = 실제 걸린 시간 ÷ 예상 시간 (최근 기록의 중앙값).

    - 예상 10분 이상, 실제 5분 이상인 기록만 쓴다 (세트 몇 개만 하고 저장한 경우는 제외).
    - 한 번 이상한 값이 전체를 흔들지 않게 0.6 ~ 1.6 으로 자르고, 평균 대신 중앙값을 쓴다.
    - 쓸 수 있는 기록이 2개 미만이면 1.0 (아직 판단하지 않음)
    """
    ratios = []
    for w in workouts:
        planned, actual = w.get("planned_minutes") or 0, w.get("actual_minutes") or 0
        if planned >= 10 and actual >= 5:
            ratios.append(min(1.6, max(0.6, actual / planned)))
        if len(ratios) >= recent:
            break
    if len(ratios) < 2:
        return 1.0
    ratios.sort()
    mid = len(ratios) // 2
    value = ratios[mid] if len(ratios) % 2 else (ratios[mid - 1] + ratios[mid]) / 2
    return round(value, 2)


def last_review(workouts):
    """가장 최근에 평가를 남긴 운동 (없으면 None). workouts 는 최근 순서"""
    return next((w for w in workouts if w.get("rating")), None)


def rating_summary(workouts):
    rated = [w for w in workouts if w.get("rating")]
    tags = {}
    for w in rated:
        for t in w.get("tags") or []:
            tags[t] = tags.get(t, 0) + 1
    return {
        "count": len(rated),
        "average": round(sum(w["rating"] for w in rated) / len(rated), 1) if rated else None,
        "tags": sorted(tags.items(), key=lambda kv: -kv[1]),
        "recent": rated[:5],
    }
