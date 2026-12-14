"""AI 코치: 오늘의 루틴 추천과 주간 피드백

흐름
  1) 내 정보(프로필) + 오늘 상황 + 운동 기록을 정리한다.
  2) data/exercises.json 에서 지금 할 수 있는 종목만 후보로 추린다.
     (운동 장소의 장비, 운동 경력, 아픈 부위를 고려)
  3) AI에게 후보 안에서만 고르게 하고, 오늘 상황에 직접 답하도록 요청한다.
  4) AI를 쓸 수 없으면 같은 정보로 기본 규칙 루틴을 만든다.

.env 의 AI_PROVIDER 로 사용할 AI를 고른다.
  - gemini    : Google Gemini API (무료 사용량이 있어 학생 프로젝트에 추천)
  - anthropic : Claude API
"""
import contextvars
import json
import os
import random
import re
import time
from datetime import date, timedelta

import requests

import exercise_library as lib
import progress
import splits
from database import PARTS

# AI 호출 전에 부르는 검사 함수 (app.py 가 회원별 하루 사용 횟수 제한을 넣는다). 막아야 하면 이유 글자를 돌려준다.
AI_GATE = None
# 회원의 운동 속도: 실제 걸린 시간 ÷ 예상 시간. 1.2 면 예상보다 20% 오래 걸리는 사람 (app.py 가 요청마다 넣는다)
PACE = contextvars.ContextVar("pace", default=1.0)


# ================================================================ 공통 도우미
def _today():
    return date.today().isoformat()


def _recent(logs, days):
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    return [l for l in logs if l["date"] >= since]


def _last_trained(logs):
    result = {p: None for p in PARTS}
    for l in logs:
        if l["part"] in result and (result[l["part"]] is None or l["date"] > result[l["part"]]):
            result[l["part"]] = l["date"]
    return result


def _days_ago(d):
    if not d:
        return 99
    return (date.today() - date.fromisoformat(d)).days


def _last_of(logs, name):
    ex = lib.find(name)
    names = {name} if not ex else {ex["name"], *ex["aliases"]}
    names = {n.replace(" ", "") for n in names}
    same = [l for l in logs if l["name"].replace(" ", "") in names]
    same.sort(key=lambda l: (l["date"], l["createdAt"]), reverse=True)
    return same[0] if same else None


def _log_line(l):
    return f'{l["date"]} {l["part"]}/{l["name"]} {l["weight"]}kg x {l["reps"]}회 x {l["sets"]}세트 (체감:{l["feel"]})'


def _profile_text(p):
    if not p:
        return "(입력 안 함)"
    parts = [
        f'성별 {p.get("sex") or "-"}',
        f'나이 {p.get("age") or "-"}세',
        f'키 {p.get("height") or "-"}cm',
        f'몸무게 {p.get("weight") or "-"}kg',
        f'운동 경력 {p.get("experience") or "-"}',
        f'목표 {p.get("goal") or "-"}',
        f'주 {p.get("days_per_week") or "-"}회 운동',
        f'운동 장소 {p.get("place") or "헬스장"}',
        f'몸 상태 {lib.body_text(p)}',
    ]
    if p.get("memo"):
        parts.append(f'메모 "{p["memo"]}"')
    return ", ".join(parts)


# ================================================================ 운동 선호
DISLIKE_CATEGORIES = ["통증·불편", "지루함", "자극이 잘 안 옴", "자세가 어려움", "기구·환경 문제", "시간이 오래 걸림", "너무 힘듦", "기타"]
LIKE_CATEGORIES = ["자극이 잘 옴", "재미있음", "효과를 느낌", "자세가 편함", "기록이 늘어서", "기타"]

_RULE_CATEGORIES = {
    "dislike": [
        ("통증·불편", r"아프|아파|통증|불편|부담|시큰|결려|결리|다쳤|다친|부상|찌릿|무리가"),
        ("자극이 잘 안 옴", r"자극.{0,4}(안|없|약|모르)|느낌이 안|잘 안 와|안 느껴"),
        ("자세가 어려움", r"자세|폼|어렵|헷갈|균형|어색"),
        ("기구·환경 문제", r"기구|자리|기다|대기|세팅|원판|사람이 많|붐"),
        ("시간이 오래 걸림", r"오래 걸|시간이"),
        ("너무 힘듦", r"힘들|숨|토할|빡세|버거"),
        ("지루함", r"지루|재미없|심심|단조|귀찮"),
    ],
    "like": [
        ("자극이 잘 옴", r"자극|펌핑|타는 느낌|잘 와|잘 느껴"),
        ("기록이 늘어서", r"기록|중량|무게.{0,6}(늘|올)"),
        ("효과를 느낌", r"효과|커지|커져|넓어|두꺼|늘었|변화|라인"),
        ("자세가 편함", r"편하|쉽|안정|부담이 없|부담 없"),
        ("재미있음", r"재미|즐거|좋아|신나|뿌듯"),
    ],
}


def _rule_analysis(ex, pref, reason):
    category = "기타"
    for cat, pattern in _RULE_CATEGORIES[pref]:
        if re.search(pattern, reason):
            category = cat
            break
    pain_area = next((a for a in lib.PAIN_AREAS if re.search(lib._area_re(a), reason)), None) if category == "통증·불편" else None
    return {"category": category, "summary": reason[:40], "pain_area": pain_area, "traits": [], "source": "rule"}


def analyze_preference(ex, pref, reason):
    """회원이 적은 선호/비선호 이유 한 줄을 분석해 루틴 추천에 쓸 형태로 바꾼다.

    돌려주는 값: {category, summary, pain_area, traits, source}
      category  : 이유의 종류 (DISLIKE_CATEGORIES / LIKE_CATEGORIES 중 하나)
      summary   : 20자 안팎 요약
      pain_area : 통증이 이유라면 어디가 아픈지 (어깨, 허리, 고관절, 무릎, 발목, 손목, 팔꿈치, 목)
      traits    : 이 이유에서 읽히는 운동 취향 (예: "어깨에 부담 가는 프레스 회피", "머신보다 프리웨이트 선호")
    """
    cats = DISLIKE_CATEGORIES if pref == "dislike" else LIKE_CATEGORIES
    prompt = f"""회원이 운동 종목에 대해 남긴 한 줄 이유를 분석해. 헬스 트레이너가 다음 루틴을 짤 때 참고할 정보만 뽑아.

종목: {ex["name"]} ({ex["part"]}/{ex["area"]}, {ex["type"]}, {ex["equipment"]})
선호: {"좋아함" if pref == "like" else "별로임"}
이유: "{reason}"

- category: 다음 중 하나 {cats}
- summary: 이유를 20자 안팎으로 요약
- pain_area: 통증·불편이 이유라면 {lib.PAIN_AREAS} 중 해당 부위, 아니면 null
- traits: 다른 종목을 고를 때도 쓸 수 있는 취향 0~2개, 각 20자 이내 (예: "머신보다 프리웨이트 선호", "반복 많은 고립 운동 지루해함"). 근거 없으면 빈 배열.

JSON만: {{"category":"","summary":"","pain_area":null,"traits":[]}}"""
    text, _ = ask_ai(prompt, max_tokens=300, want_json=True, temperature=0.2)
    data = _extract_json(text)
    if data and data.get("category") in cats:
        area = data.get("pain_area") if data.get("pain_area") in lib.PAIN_AREAS else None
        traits = [_plain(t)[:30] for t in (data.get("traits") or []) if isinstance(t, str) and t.strip()][:2]
        return {"category": data["category"], "summary": _plain(data.get("summary"))[:40] or reason[:40],
                "pain_area": area, "traits": traits, "source": "ai"}
    return _rule_analysis(ex, pref, reason)


def _prefs(profile):
    return (profile or {}).get("prefs") or {}


def _pref_mark(ex, profile):
    """후보 종목표에 붙일 선호·몸 상태 표시"""
    careful = lib.caution_areas(profile) & set(ex["avoid_if_pain"])
    mark = f' | ⚠조심 부위({", ".join(sorted(careful))})' if careful else ""
    p = _prefs(profile).get(ex["id"])
    if not p:
        return mark
    a = p.get("analysis") or {}
    why = a.get("summary") or p.get("reason") or ""
    tag = "★선호" if p["pref"] == "like" else "▽비선호"
    return mark + f' | {tag}' + (f'({a.get("category", "")}: {why})' if why else "")


def _prefs_text(profile):
    """프롬프트에 넣을 '운동 선호' 요약: 종목별 선호와 이유 분석, 그리고 전체 경향"""
    prefs = _prefs(profile)
    if not prefs:
        return "(입력 안 함)"
    likes, dislikes, traits, cats = [], [], [], {}
    for ex_id, p in prefs.items():
        ex = lib.BY_ID.get(ex_id)
        if not ex:
            continue
        a = p.get("analysis") or {}
        why = f' - {a.get("category")}: {a.get("summary")}' if a else ""
        (likes if p["pref"] == "like" else dislikes).append(f'{ex["name"]}({ex["part"]}, {ex["equipment"]}){why}')
        traits += a.get("traits") or []
        if a.get("category"):
            key = ("좋아하는 이유: " if p["pref"] == "like" else "싫어하는 이유: ") + a["category"]
            cats[key] = cats.get(key, 0) + 1
    # 장비·종류별 경향 (좋아요 - 별로예요)
    lean = {}
    for ex_id, p in prefs.items():
        ex = lib.BY_ID.get(ex_id)
        if ex:
            for k in (ex["equipment"], ex["type"] + " 운동"):
                lean[k] = lean.get(k, 0) + (1 if p["pref"] == "like" else -1)
    lean_txt = ", ".join(f"{k} {'선호' if v > 0 else '비선호'}" for k, v in sorted(lean.items(), key=lambda x: -abs(x[1])) if abs(v) >= 2)
    out = [f"좋아하는 종목: {', '.join(likes) or '없음'}", f"별로인 종목: {', '.join(dislikes) or '없음'}"]
    if cats:
        out.append("이유 분포: " + ", ".join(f"{k} {v}개" for k, v in cats.items()))
    if traits:
        out.append("이유에서 읽힌 취향: " + ", ".join(dict.fromkeys(traits)))
    if lean_txt:
        out.append("장비·종류 경향: " + lean_txt)
    caution = lib.caution_areas(profile)
    if caution:
        out.append(f"조심해야 하는 부위(몸 상태·통증 이유): {', '.join(sorted(caution))} → 이 부위에 부담 주는 종목은 되도록 줄여")
    return "\n".join(out)


def _apply_plan(opt, logs, profile):
    """주간 분할·성장 기록을 opt 에 붙인다. 부위를 고르지 않았으면 오늘 분할 차례를 기본 부위로 쓴다."""
    sore = lib.sore_parts_in_text(opt.get("text", ""))
    today = splits.today(profile, logs, avoid_parts=sore)
    opt["split"] = today
    opt["split_text"] = f'{today["type"]} 분할, 오늘 차례: {today["name"]}({", ".join(today["parts"])}). {today["reason"]}'
    if not opt.get("parts") and not _wanted_parts(opt, lib.pains_in_text(opt.get("text", ""))):
        opt["plan_parts"] = today["parts"]
    deload = progress.deload_advice(logs)
    opt["deload"] = bool(deload)
    if deload and opt.get("cond") != "피곤함":
        opt["cond"] = "쉬어 가는 주"  # 무게 15% 낮춤 (_suggest_weight)
    pl = progress.plateaus(logs)
    bits = []
    if deload:
        bits.append("쉬어 가는 주 권장: " + deload["message"])
    if pl:
        bits.append("정체 종목: " + ", ".join(f'{p["name"]}(최근 {p["sessions"]}번 기록이 안 늘었음{", 마지막 체감 힘듦" if p["hard"] else ""})' for p in pl))
    opt["progress_text"] = " / ".join(bits) or "특이 사항 없음"

    # 지난 루틴 만족도 평가 (app.py 가 opt["review"] 로 넣어 준다)
    review = opt.get("review")
    opt["review_text"] = "없음"
    if review and review.get("rating"):
        tags = review.get("tags") or []
        opt["review_text"] = (f'{review["date"]} {review.get("title", "")} → 별점 {review["rating"]}/5'
                              + (f', {", ".join(tags)}' if tags else "")
                              + (f', 한 줄: "{review["comment"]}"' if review.get("comment") else ""))
        if "너무 힘들었어요" in tags and _days_ago(review["date"]) <= 7 and opt.get("cond") == "보통":
            opt["cond"] = "지난 루틴이 힘들었음"  # 무게 5% 낮춤 (_suggest_weight)


def _wanted_parts(opt, pains):
    """선택한 부위 칩 + 상황 문장에 나온 부위 (단, '어깨가 아파'처럼 통증으로 나온 건 제외)"""
    wanted = list(opt["parts"]) or list(opt.get("plan_parts") or [])
    for p in PARTS:
        if p in (opt["text"] or "") and p not in pains and p not in wanted:
            if re.search(p + r".{0,6}(하고 싶|할래|위주|조지|집중|하자)", opt["text"]):
                wanted.append(p)
    return wanted


def _suggest_weight(ex, logs, profile, cond):
    """지난 기록과 체감으로 오늘 무게를 정한다. 기록이 없으면 몸무게로 추정."""
    prev = _last_of(logs, ex["name"])
    if prev:
        w, reps = prev["weight"], prev["reps"]
        if prev["feel"] == "쉬움":
            w = w + ex["increment"]
            why = f'지난번 {prev["weight"]}kg × {prev["reps"]}회가 쉬웠다고 해서 {ex["increment"]}kg 올렸어요.'
        elif prev["feel"] == "힘듦":
            why = f'지난번 {prev["weight"]}kg이 힘들었어요. 무게는 그대로 두고 자세와 횟수를 채워 봐요.'
        else:
            reps += 1
            why = f'지난번 {prev["weight"]}kg × {prev["reps"]}회가 적당했어요. 같은 무게로 1회 더 해 봐요.'
        source = "record"
    else:
        w = lib.estimate_start_weight(ex, profile)
        reps = None
        why = "처음 기록하는 종목이라 몸무게와 경력으로 시작 무게를 추정했어요. 가볍다면 다음에 '쉬움'을 눌러 주세요." if w else "맨몸이나 보조 무게로 하는 종목이에요."
        source = "estimate"
    if cond == "피곤함" and w:
        w = w * 0.9
    if cond == "쉬어 가는 주" and w:
        w = w * 0.85
    if cond == "지난 루틴이 힘들었음" and w:
        w = w * 0.95
    step = ex["increment"] or 0.5
    w = round(round(w / step) * step, 1) if w else 0
    return w, reps, why, source


# ================================================================ AI 호출
def ask_ai(prompt, max_tokens=2000, want_json=False, temperature=0.9):
    """설정된 AI에 프롬프트를 보낸다. (답변 텍스트, 실패 이유) 를 돌려준다."""
    if AI_GATE:
        blocked = AI_GATE()
        if blocked:
            return None, blocked
    provider = os.getenv("AI_PROVIDER", "gemini").lower()
    try:
        if provider == "anthropic":
            key = os.getenv("ANTHROPIC_API_KEY")
            if not key:
                return None, ".env(Replit 은 Secrets)에 ANTHROPIC_API_KEY 가 없어요."
            res = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": os.getenv("AI_MODEL") or "claude-sonnet-4-5",
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=60,
            )
            res.raise_for_status()
            return res.json()["content"][0]["text"], None

        key = os.getenv("GEMINI_API_KEY")
        if not key or "여기에" in key:
            return None, ".env(Replit 은 Secrets)에 GEMINI_API_KEY 가 없어요."
        config = {"temperature": temperature, "maxOutputTokens": max_tokens * 4}
        if want_json:
            config["responseMimeType"] = "application/json"
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": config}

        model = os.getenv("AI_MODEL") or _gemini_model(key)
        res = _gemini_post(model, key, body)
        if res.status_code in (500, 503):
            # 서버가 붐빌 때: 잠깐 쉬고 한 번 더, 그래도 안 되면 가벼운 다른 모델로
            time.sleep(1.5)
            res = _gemini_post(model, key, body)
            if res.status_code in (500, 503):
                backup = _gemini_backup_model(key, model)
                if backup:
                    print(f"[AI] '{model}' 이(가) 붐벼서 '{backup}' 로 다시 시도합니다.")
                    res = _gemini_post(backup, key, body)
        if res.status_code == 404:
            # 모델 이름이 바뀌었거나 없어진 경우: 내 키로 쓸 수 있는 모델을 찾아 한 번 더 시도
            _MODEL_CACHE.clear()
            fallback = _gemini_model(key)
            print(f"[AI] 모델 '{model}' 을(를) 찾을 수 없어 '{fallback}' 로 다시 시도합니다.")
            if fallback and fallback != model:
                res = _gemini_post(fallback, key, body)
        res.raise_for_status()
        return res.json()["candidates"][0]["content"]["parts"][0]["text"], None
    except requests.HTTPError as e:
        code = e.response.status_code
        print("[AI 호출 실패]", e, e.response.text[:500])
        reasons = {
            400: "API 키나 요청 형식이 올바르지 않아요. .env 의 키를 확인해 주세요.",
            401: "API 키가 올바르지 않아요. .env 의 키를 확인해 주세요.",
            403: "이 API 키로는 사용할 수 없어요. 키가 활성화되어 있는지 확인해 주세요.",
            404: "모델을 찾지 못했어요. .env 의 AI_MODEL 을 비워 두세요.",
            429: "무료 사용 한도에 걸렸어요. 1~2분 뒤에 다시 시도해 주세요.",
        }
        msg = reasons.get(code) or ("AI 서버가 잠시 붐벼요. 잠시 뒤에 다시 시도해 주세요." if code >= 500 else "AI 서버가 오류를 돌려줬어요.")
        return None, f"{msg} ({code})"
    except Exception as e:
        print("[AI 호출 실패]", repr(e))
        return None, "AI 서버에 연결하지 못했어요."


# ---------------------------------------------------------------- Gemini 모델 자동 선택
_MODEL_CACHE = {}
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"


def _gemini_post(model, key, body):
    return requests.post(f"{GEMINI_URL}/models/{model}:generateContent", params={"key": key}, json=body, timeout=60)


def _gemini_model(key):
    """내 API 키로 쓸 수 있는 모델 목록을 받아, 가장 최신의 정식(flash) 모델을 고른다.

    모델 이름은 Google이 자주 바꾸기 때문에 코드에 고정해 두지 않는다.
    .env 의 AI_MODEL 에 이름을 적으면 그 모델을 우선 사용한다.
    """
    if "name" in _MODEL_CACHE:
        return _MODEL_CACHE["name"]
    try:
        res = requests.get(f"{GEMINI_URL}/models", params={"key": key, "pageSize": 1000}, timeout=20)
        res.raise_for_status()
        models = [
            m["name"].split("/", 1)[-1]
            for m in res.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
        ]
    except Exception as e:
        print("[AI] 모델 목록을 받지 못했어요:", repr(e))
        return "gemini-2.5-flash"

    skip = ("preview", "exp", "image", "tts", "audio", "live", "embedding", "vision", "thinking", "learnlm", "gemma")

    def score(name):
        ver = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        return (
            "flash" in name,                     # 빠르고 무료 사용량이 넉넉한 flash 우선
            not any(w in name for w in skip),     # 미리보기·특수 모델 제외
            "lite" not in name,                   # lite 보다 일반 flash
            float(ver.group(1)) if ver else 0,    # 높은 버전 우선
            not re.search(r"-\d{3}$", name),       # 'gemini-x-flash-001' 보다 별칭 이름 우선
        )

    gemini = [m for m in models if m.startswith("gemini")]
    if not gemini:
        return "gemini-2.5-flash"
    _MODEL_CACHE["all"] = sorted(gemini, key=score, reverse=True)
    best = max(gemini, key=score)
    print(f"[AI] 사용할 Gemini 모델: {best}")
    _MODEL_CACHE["name"] = best
    return best


def _gemini_backup_model(key, current):
    """붐빌 때 쓸 두 번째 모델 (목록에서 현재 모델 다음으로 좋은 flash 모델)"""
    _gemini_model(key)
    for m in _MODEL_CACHE.get("all", []):
        if m != current and "flash" in m and not any(w in m for w in ("preview", "exp", "image", "tts", "live")):
            return m
    return None


def _extract_json(text):
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


# ================================================================ 오늘의 루틴
def make_routine(opt, logs, profile):
    """opt = {time, cond, parts, text}"""
    _apply_plan(opt, logs, profile)
    pains = lib.pains_in_text(opt["text"])
    pool = lib.candidates(profile, pains)
    wanted = _wanted_parts(opt, pains)
    if wanted:
        focused = [e for e in pool if e["part"] in wanted or e["part"] == "코어"]
        pool = focused or pool

    # 후보 종목표: AI가 이 안에서만 고르게 한다
    lines = []
    for ex in pool:
        w, _, _, source = _suggest_weight(ex, logs, profile, opt["cond"])
        prev = _last_of(logs, ex["name"])
        hist = f'최근 {prev["date"]} {prev["weight"]}kg×{prev["reps"]} ({prev["feel"]})' if prev else f'기록 없음, 추정 시작 {w}kg'
        lines.append(f'{ex["id"]} | {ex["name"]} | {ex["part"]}/{ex["area"]} | {ex["type"]} | {ex["equipment"]} | 권장 {ex["rep_range"]}회 | 오늘 권장 무게 {w}kg | {hist}{_pref_mark(ex, profile)}')

    last = _last_trained(logs)
    recent = "\n".join(_log_line(l) for l in _recent(logs, 21)) or "(기록 없음)"

    prompt = f"""너는 한국어로 말하는 헬스 퍼스널 트레이너야. 회원이 헬스장에 막 도착해서 오늘 뭘 할지 물어봤어.
회원이 직접 적은 '오늘 상황'을 가장 중요하게 반영해. 상황이 다르면 루틴도 분명히 달라져야 해.

[회원 정보]
{_profile_text(profile)}

[오늘]
날짜: {_today()} ({"월화수목금토일"[date.today().weekday()]}요일)
가용 시간: {opt["time"]}분
컨디션: {opt["cond"]}
선택한 부위: {", ".join(opt["parts"]) or "선택 안 함"}
회원이 적은 오늘 상황: "{opt["text"] or "(따로 적지 않음)"}"
문장에서 감지한 통증 부위: {", ".join(pains) or "없음"} (이 부위에 부담 주는 종목은 이미 후보에서 뺐음)
문장에서 감지한 지친 부위: {", ".join(lib.sore_parts_in_text(opt["text"])) or "없음"} (회원이 원하지 않는 한 오늘은 쉬게 해)

[부위별 마지막 운동]
{chr(10).join(f"- {k}: {v + f' ({_days_ago(v)}일 전)' if v else '기록 없음'}" for k, v in last.items())}

[주간 분할] {opt["split_text"]}
[성장 기록] {opt["progress_text"]}
[지난 루틴 평가] {opt["review_text"]}
[운동 속도] 이 회원은 실제로 예상 시간의 {PACE.get():.2f}배가 걸려. 아래 시간 계산 결과에 이 값을 곱해서 판단해.

[운동 선호] (회원이 직접 남긴 좋아요/별로예요와 이유 분석)
{_prefs_text(profile)}

[최근 3주 기록]
{recent}

[후보 종목] id | 이름 | 부위/세부 | 종류 | 장비 | 권장 반복 | 오늘 권장 무게 | 최근 기록
{chr(10).join(lines)}

[규칙]
1. 종목은 반드시 후보 종목의 id 로만 골라. 목록에 없는 종목은 쓰지 마.
2. 시간에 맞춰 종목 수를 정해: 30분 3개, 45분 4개, 60분 5개, 90분 6~7개. 복합 운동을 먼저, 고립 운동을 뒤에.
   종목 하나의 시간은 대략 '세트 × (횟수 × 4초) + (세트 - 1) × 휴식 + 준비 시간(바벨 3분, 그 외 1분)'이야. 워밍업 5분을 더한 합계가 반드시 {round(opt["time"] * MIN_RATIO)}~{opt["time"]}분 사이가 되게 종목 수, 세트 수, 휴식을 정해. 가용 시간을 넘기면 안 되고, 너무 짧아도 안 돼.
3. 48시간 안에 한 부위는 회원이 원하지 않는 한 피해.
4. 무게는 '오늘 권장 무게'를 기본으로 하되, 컨디션과 상황에 맞게 조절해도 돼. 조절했다면 note 에 이유를 써.
5. 회원 목표에 맞춰 반복 수를 정해: 근력 4~6회, 근비대 8~12회, 다이어트·체력 12~15회와 짧은 휴식.
6. situation_reply 는 회원이 적은 말에 대한 답 1~2문장이야. 회원이 말한 사실과 그에 따라 루틴을 어떻게 바꿨는지만 말해. 상황을 안 적었다면 기록을 근거로 말해.
7. reason 은 왜 이 부위와 종목을 골랐는지 기록을 근거로 2문장.
8. note 는 이 종목의 무게·횟수를 그렇게 정한 이유 한 문장.
9. rest 는 세트 사이 휴식 초.
10. 회원 정보의 몸 상태를 따라. '아픔' 부위에 부담 주는 종목은 이미 후보에서 뺐어. ⚠조심 부위 표시가 있는 종목은 꼭 필요할 때만 넣고, 넣는다면 권장 무게보다 가볍게 하고 note 에 이유를 써.
11. 부위를 고르지 않았다면 [주간 분할]의 오늘 차례 부위로 짜. 쉬어 가는 주를 권하는 상태라면 무게를 권장보다 10~15% 낮추고 세트를 줄여. 정체 종목은 반복 수나 종목 변형을 바꾸는 식으로 변화를 줘.
12. 운동 선호를 반영해. ★선호 종목은 오늘 부위에 맞으면 우선 넣고, ▽비선호 종목은 대신할 종목이 있으면 빼. 이유 분석과 취향(예: 지루함, 자세가 어려움, 머신 선호)은 비슷한 다른 종목을 고를 때도 참고해. 선호 때문에 고르거나 뺐다면 reason 에 한 번 짧게 밝혀.
13. [지난 루틴 평가]를 반영해. '너무 힘들었어요'면 세트나 무게를 조금 줄이고, '너무 쉬웠어요'면 조금 늘리고, '시간이 부족했어요'면 종목 수를 줄여. 별점이 낮고 한 줄 평이 있으면 그 이유를 피해서 짜. 반영했다면 situation_reply 에 한 문장으로 밝혀.

[말투]
- 차분하고 담백한 존댓말. 실제 트레이너가 회원 기록지를 보며 짧게 설명하는 느낌.
- 느낌표, 이모지, 감탄사, 과장된 수식어를 쓰지 마. ("폭발", "불태우는", "쥐어짜는", "제대로", "확실하게", "꽉 채우는" 같은 말 금지)
- "~시군요", "~해 드리겠습니다!" 같은 맞장구나 다짐도 쓰지 마.
- 나쁜 예: "오늘 안쪽 가슴 라인을 제대로 모아서 꽉 채우고 싶으시군요! 확실하게 넣어드리겠습니다."
- 좋은 예: "가슴 안쪽을 원하셔서 프레스 2개 뒤에 플라이와 케이블 크로스오버를 넣었어요. 어깨에 부담이 적은 순서로 배치했어요."

다음 JSON 형식으로만 답해:
{{"situation_reply":"","reason":"","warmup":"","cautions":[""],"exercises":[{{"id":"","sets":3,"reps":10,"weight":40,"rest":90,"note":""}}]}}"""

    text, error = ask_ai(prompt, want_json=True, temperature=0.7)
    data = _extract_json(text)
    if data and isinstance(data.get("exercises"), list):
        routine = _finish_ai_routine(data, pool, logs, profile, opt)
        if routine:
            return routine
        error = "AI가 목록에 없는 종목을 골라서 기본 규칙으로 바꿨어요."

    routine = rule_routine(opt, logs, profile)
    routine["message"] = f"AI를 쓰지 못해 기본 규칙으로 만들었어요. {error or ''}".strip()
    return routine


def est_minutes(card):
    """종목 하나에 걸리는 예상 시간(분). 화면(app.js)의 estMinutes 와 같은 계산.

    세트 × 한 세트 시간(횟수 × 4초, 'n초' 종목은 n초) + (세트 - 1) × 휴식 + 준비 시간
    준비 시간: 바벨·스미스머신 3분(원판 끼우기, 가벼운 준비 세트), 맨몸 30초, 그 외 1분
    마지막에 회원의 운동 속도(PACE)를 곱한다. 실제 기록이 쌓이기 전에는 1.0
    """
    sets = max(1, int(card.get("sets") or 1))
    reps = max(1, int(card.get("reps") or 10))
    rest = int(card.get("rest") or 60)
    work = reps if "초" in str(card.get("rep_range", "")) else reps * 4
    setup = {"바벨": 180, "스미스머신": 180, "맨몸": 30}.get(card.get("equipment"), 60)
    return (sets * work + (sets - 1) * rest + setup) / 60 * PACE.get()


WARMUP_MIN = 5


MIN_RATIO = 0.75  # 예상 시간은 가용 시간의 75% ~ 100% 사이로 맞춘다


def total_minutes(exercises):
    return WARMUP_MIN + sum(est_minutes(e) for e in exercises)


def time_window(minutes):
    return minutes * MIN_RATIO, minutes


def _fit_time(exercises, minutes, filler=(), make_card=None):
    """예상 시간(워밍업 포함)을 가용 시간의 75%~100% 안으로 맞춘다. 가용 시간은 절대 넘지 않는다.

    너무 길면: 고립 운동 세트 → 마지막 종목 → 휴식 순서로 줄인다.
    너무 짧으면: 종목 추가(같은 부위, 좋아요 우선) → 세트 추가 → 휴식 늘리기 순서로 채운다.
    filler    : 추가할 수 있는 종목 후보 (우선순위 순서)
    make_card : 종목 정보 → 화면용 카드로 바꾸는 함수
    """
    lo, hi = time_window(minutes)

    def rest_cap(e):
        return 150 if e.get("type") == "복합" else 90

    def shrink():
        for _ in range(60):
            if total_minutes(exercises) <= hi:
                return
            long_rest = [e for e in exercises if e["rest"] > rest_cap(e)]
            many_sets = [e for e in exercises if e["sets"] > (4 if e.get("type") == "복합" else 3)]
            iso = [e for e in exercises if e.get("type") == "고립" and e["sets"] > 2]
            if long_rest:                      # 1) 지나치게 긴 휴식부터 줄이고
                long_rest[-1]["rest"] = max(rest_cap(long_rest[-1]), long_rest[-1]["rest"] - 30)
            elif many_sets:                    # 2) 많은 세트를 보통 수준으로
                many_sets[-1]["sets"] -= 1
            elif len(exercises) > 2:           # 3) 마지막 종목 빼기
                exercises.pop()
            elif iso:                          # 4) 그래도 길면 고립 운동 2세트까지
                iso[-1]["sets"] -= 1
            elif any(e["rest"] > 60 for e in exercises):
                for e in exercises:
                    e["rest"] = max(60, e["rest"] - 30)
            elif any(e["sets"] > 2 for e in exercises):
                max(exercises, key=lambda e: e["sets"])["sets"] -= 1
            else:
                return

    def fits(extra):
        return total_minutes(exercises) + extra <= hi

    def next_from_queue():
        """아직 루틴에 없는 세부 부위(예: 어깨 뒤)를 먼저 골라 비슷한 종목이 겹치지 않게"""
        areas = {(lib.find(e["name"]) or {}).get("area") for e in exercises}
        for i, ex in enumerate(queue):
            if ex["area"] not in areas:
                return queue.pop(i)
        return queue.pop(0)

    shrink()
    names = {e["name"] for e in exercises}
    queue = [ex for ex in filler if ex["name"] not in names]
    target_count = max(len(exercises), round(minutes / 10))  # 60분이면 6종목 정도

    for _ in range(60):
        if total_minutes(exercises) >= lo:
            break
        changed = False
        # 1) 종목 수가 적으면 종목 추가
        if len(exercises) < target_count and make_card:
            while queue and not changed:
                card = make_card(next_from_queue())
                for sets in (card["sets"], 2):
                    card["sets"] = sets
                    if fits(est_minutes(card)):
                        exercises.append(card)
                        changed = True
                        break
        # 2) 세트 추가 (복합 5세트, 고립 4세트까지)
        if not changed:
            for e in sorted(exercises, key=lambda e: (e["sets"], e.get("type") != "복합")):
                cap = 5 if e.get("type") == "복합" else 4
                if e["sets"] < cap:
                    e["sets"] += 1
                    if fits(0):
                        changed = True
                        break
                    e["sets"] -= 1
        # 3) 그래도 짧으면 종목 더 추가
        if not changed and make_card:
            while queue and not changed:
                card = make_card(next_from_queue())
                for sets in (card["sets"], 2):
                    card["sets"] = sets
                    if fits(est_minutes(card)):
                        exercises.append(card)
                        changed = True
                        break
        # 4) 마지막으로 휴식 늘리기
        if not changed:
            for e in exercises:
                cap = 150 if e.get("type") == "복합" else 90
                if e["rest"] < cap:
                    e["rest"] += 15
                    if fits(0):
                        changed = True
                        break
                    e["rest"] -= 15
        if not changed:
            break
    shrink()
    return exercises


def _other_parts(pool, parts, used, logs, opt, rank=None):
    """고른 부위만으로 시간을 다 못 채울 때 쓸 다른 부위 종목 (지쳤다고 한 부위, 48시간 안에 한 부위는 빼고 코어 우선)"""
    sore = set(lib.sore_parts_in_text(opt.get("text", "")))
    last = _last_trained(logs)
    ok_parts = [p for p in PARTS if p not in parts and p not in sore and _days_ago(last.get(p)) >= 2]
    ok_parts.sort(key=lambda p: (p != "코어", -_days_ago(last.get(p))))
    out = []
    for p in ok_parts:
        items = [e for e in pool if e["part"] == p and e["id"] not in used]
        out += sorted(items, key=rank) if rank else items
    return out


def _filler_card(ex, logs, profile, opt, pool_ids):
    """시간을 채우려고 더 넣는 종목의 카드"""
    goal = (profile or {}).get("goal")
    reps = {"근력": 5, "근비대": 10, "다이어트": 14, "체력·건강": 12}.get(goal)
    rest = (120 if ex["equipment"] in ("바벨", "스미스머신") else 90) if ex["type"] == "복합" else 60
    card = _exercise_card(ex, {"sets": 3, "reps": reps, "rest": rest}, logs, profile, opt, pool_ids)
    return card


def _title(exercises):
    """루틴 이름은 AI에게 맡기지 않고 부위와 종목 수로 담백하게 만든다. 예) 가슴·팔 4종목"""
    parts = []
    for e in exercises:
        if e["part"] not in parts:
            parts.append(e["part"])
    return f'{"·".join(parts)} {len(exercises)}종목'


def _plain(text):
    """AI 문장에서 느낌표·이모지를 걷어 내 차분한 문장으로 만든다."""
    if not text:
        return ""
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", str(text))
    text = re.sub(r"!+", ".", text)
    text = re.sub(r"\.{2,}", ".", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _finish_ai_routine(data, pool, logs, profile, opt):
    """AI 답변을 검증하고, 운동 정보(자세 팁, 대체 종목)를 붙인다."""
    pool_ids = {e["id"] for e in pool}
    exercises, used = [], set()
    for item in data["exercises"]:
        if not isinstance(item, dict):
            continue
        ex = lib.BY_ID.get(item.get("id")) or lib.find(item.get("name"))
        if not ex or ex["id"] not in pool_ids or ex["id"] in used:
            continue  # 목록에 없는 종목이나 중복은 버린다
        used.add(ex["id"])
        exercises.append(_exercise_card(ex, item, logs, profile, opt, pool_ids))
    if len(exercises) < 2:
        return None
    # AI가 짠 루틴도 가용 시간의 75~100% 안으로 맞춘다 (같은 부위 후보로 채우고, 넘치면 줄인다)
    prefs = _prefs(profile)
    parts = {e["part"] for e in exercises}
    rank = lambda e: ({"like": 0, "dislike": 2}.get((prefs.get(e["id"]) or {}).get("pref"), 1),
                      _last_of(logs, e["name"]) is None, e["type"] == "복합", e["level"])
    filler = sorted([e for e in pool if e["part"] in parts and e["id"] not in used], key=rank)
    filler += _other_parts(pool, parts, used, logs, opt, rank)  # 같은 부위로 다 못 채우면 쉬었던 다른 부위
    _fit_time(exercises, opt["time"], filler, lambda ex: _filler_card(ex, logs, profile, opt, pool_ids))
    return {
        "situation_reply": _plain(data.get("situation_reply", "")),
        "title": _title(exercises),
        "reason": _plain(data.get("reason", "")),
        "warmup": _plain(data.get("warmup", "")),
        "cautions": [_plain(c) for c in data.get("cautions", []) if c],
        "exercises": exercises,
        "source": "ai",
    }


def _num(value, default, cast):
    """AI가 "10회", "8-12" 처럼 숫자가 아닌 값을 줘도 안전하게 숫자로 바꾼다."""
    if value is None:
        return default
    try:
        return cast(value)
    except (TypeError, ValueError):
        found = re.findall(r"\d+(?:\.\d+)?", str(value))
        return cast(float(found[0])) if found else default


def _exercise_card(ex, item, logs, profile, opt, pool_ids):
    w, reps, why, _ = _suggest_weight(ex, logs, profile, opt["cond"])
    alts = []
    for alt_id in ex["alternatives"]:
        alt = lib.BY_ID.get(alt_id)
        if alt and alt["id"] in pool_ids:
            aw, _, _, _ = _suggest_weight(alt, logs, profile, opt["cond"])
            alts.append({"name": alt["name"], "part": alt["part"], "weight": aw, "cue": alt["cue"],
                         "equipment": alt["equipment"], "type": alt["type"], "rep_range": alt["rep_range"]})
    default_reps = int(re.findall(r"\d+", ex["rep_range"])[-1]) if re.findall(r"\d+", ex["rep_range"]) else 10
    return {
        "name": ex["name"],
        "part": ex["part"],
        "area": ex["area"],
        "equipment": ex["equipment"],
        "sets": _num(item.get("sets"), 3, int),
        "reps": _num(item.get("reps"), reps or default_reps, int),
        "weight": _num(item.get("weight"), w, float),
        "rest": _num(item.get("rest"), 120 if ex["type"] == "복합" else 60, int),
        "note": _plain(item.get("note")) or why,
        "cue": ex["cue"],
        "rep_range": ex["rep_range"],
        "type": ex["type"],
        "alternatives": alts[:3],
    }


def rule_routine(opt, logs, profile):
    """AI 없이 만드는 기본 루틴. 같은 정보(프로필, 상황 문장, 기록, 운동 정보)를 규칙으로 처리한다."""
    pains = lib.pains_in_text(opt["text"])
    pool = lib.candidates(profile, pains)
    pool_ids = {e["id"] for e in pool}
    last = _last_trained(logs)
    wanted = _wanted_parts(opt, pains)

    sore = lib.sore_parts_in_text(opt["text"])
    if wanted:
        parts = wanted
    else:
        rested = [p for p in PARTS if p != "코어" and p not in sore and _days_ago(last[p]) >= 2]
        rested.sort(key=lambda p: _days_ago(last[p]), reverse=True)
        parts = rested[:2] or ["하체", "코어"]

    count = {30: 3, 45: 4, 60: 5, 90: 7}.get(opt["time"], 4)
    if opt["cond"] == "피곤함":
        count = max(2, count - 1)

    # 부위별로 복합 → 고립 순서, 해 본 종목을 조금 더 우선, 나머지는 섞어서 매번 같지 않게
    # data/exercises.json 은 부위마다 대표 종목이 앞쪽에 오도록 정리되어 있다
    prefs = _prefs(profile)
    caution = lib.caution_areas(profile)

    def order(e):
        p = (prefs.get(e["id"]) or {}).get("pref")
        rank = {"like": 0, "dislike": 2}.get(p, 1)  # 좋아요 → 먼저, 별로예요 → 나중
        if rank == 1 and caution & set(e["avoid_if_pain"]):
            rank = 2  # 통증 때문에 별로라고 한 부위에 부담 주는 종목도 나중
        return (e["type"] != "복합", rank, _last_of(logs, e["name"]) is None, lib.EXERCISES.index(e) + random.uniform(0, 4))

    def queue(p):
        # 부위마다 복합 운동 최대 2개 → 고립 운동 → 나머지 복합 운동 순서
        items = sorted([e for e in pool if e["part"] == p], key=order)
        comp = [e for e in items if e["type"] == "복합"]
        iso = [e for e in items if e["type"] != "복합"]
        return comp[:2] + iso + comp[2:]

    queues = {p: queue(p) for p in parts}
    chosen = []
    while len(chosen) < count and any(queues.values()):
        for p in parts:
            if queues[p] and len(chosen) < count:
                chosen.append(queues[p].pop(0))

    goal = (profile or {}).get("goal")
    reps_by_goal = {"근력": 5, "근비대": 10, "다이어트": 14, "체력·건강": 12}
    exercises = []
    for ex in chosen:
        item = {"sets": 3 if opt["cond"] == "피곤함" else (4 if ex["type"] == "복합" else 3),
                "reps": reps_by_goal.get(goal),
                "rest": (120 if ex["equipment"] in ("바벨", "스미스머신") else 90) if ex["type"] == "복합" else 60}
        exercises.append(_exercise_card(ex, item, logs, profile, opt, pool_ids))
    # 남은 후보(부위별 번갈아)로 시간을 75~100% 안으로 맞춘다
    filler = []
    while any(queues.values()):
        for p in parts:
            if queues[p]:
                filler.append(queues[p].pop(0))
    used_ids = {lib.find(e["name"])["id"] for e in exercises if lib.find(e["name"])} | {e["id"] for e in filler}
    filler += _other_parts(pool, set(parts), used_ids, logs, opt, order)
    _fit_time(exercises, opt["time"], filler, lambda ex: _filler_card(ex, logs, profile, opt, pool_ids))

    reply = []
    if sore and not wanted:
        reply.append(f'{", ".join(sore)} 쪽이 지쳐 있다고 하셔서 오늘은 쉬게 두고 {", ".join(parts)} 위주로 짰어요.')
    if pains:
        reply.append(f'{", ".join(pains)}에 부담이 가는 종목은 빼고 짰어요.')
    if opt["cond"] == "피곤함":
        reply.append("피곤하다고 하셔서 종목 수와 무게를 줄였어요.")
    if opt["cond"] == "지난 루틴이 힘들었음":
        reply.append("지난 루틴이 너무 힘들었다고 평가하셔서 무게를 5% 낮췄어요.")
    if not reply:
        reply.append(f'{opt["time"]}분 안에 끝낼 수 있게 {len(exercises)}종목으로 구성했어요.')

    why = None
    if wanted and not opt["parts"] and opt.get("plan_parts") and set(parts) <= set(opt["plan_parts"]):
        why = f'{opt["split"]["reason"]} ({", ".join(parts)} 위주)'  # 주간 분할 차례대로 고른 경우
    why = why or (f'선택한 {", ".join(parts)} 위주로 골랐어요.' if wanted else \
        "최근 가장 오래 쉰 " + ", ".join(f'{p}({_days_ago(last[p]) if last[p] else "기록 없음"}{"일 전" if last[p] else ""})' for p in parts) + "를 골랐어요.")
    if opt.get("deload"):
        reply.append("최근 힘든 날이 많아서 이번엔 무게를 15% 낮춘 쉬어 가는 루틴이에요.")
    return {
        "situation_reply": " ".join(reply),
        "title": _title(exercises),
        "reason": why,
        "warmup": "가벼운 유산소 5분 + 첫 종목을 가벼운 무게로 1세트",
        "cautions": [],
        "exercises": exercises,
        "source": "rule",
    }


# ================================================================ 주간 피드백
def make_feedback(logs, profile):
    week = "\n".join(_log_line(l) for l in _recent(logs, 7)) or "(없음)"
    month = "\n".join(_log_line(l) for l in _recent(logs, 28)) or "(없음)"
    prompt = f"""너는 한국어로 말하는 헬스 코치야. 회원의 최근 운동 기록을 보고 주간 피드백을 써 줘.

[회원 정보]
{_profile_text(profile)}

[최근 7일]
{week}

[최근 4주]
{month}

조건:
- 4~6문장, 차분한 존댓말, 마크다운 없이 평문. 느낌표·이모지·과장된 표현 없이 기록 숫자로 말해.
- 회원의 목표와 주당 운동 횟수 목표에 비춰 이번 주를 평가해.
- 실제 기록의 숫자(무게, 세트, 날짜)를 최소 2번 인용해.
- 잘한 점 1개, 부족한 부위 1~2개, 무게가 3번 이상 같은 종목이 있으면 정체로 보고 해결법 1개, 다음 주 할 일 1개."""
    text, _ = ask_ai(prompt, max_tokens=900, temperature=0.7)
    if text:
        return _plain(text)

    recent = _recent(logs, 7)
    sets = {p: 0 for p in PARTS}
    for l in recent:
        if l["part"] in sets:
            sets[l["part"]] += l["sets"]
    low = [p for p in PARTS if p != "코어" and sets[p] < 6]
    days = len({l["date"] for l in recent})
    target = (profile or {}).get("days_per_week")
    goal_txt = f" 목표인 주 {target}회 중 {days}회를 했어요." if target else ""
    tip = f'{", ".join(low)} 운동이 주 6세트보다 적어요. 다음 주에는 이 부위를 먼저 챙겨 보세요.' if low else "모든 부위를 고르게 챙겼어요."
    return f"이번 주 {days}일 운동했어요.{goal_txt} {tip} (AI를 쓸 수 없어 기본 규칙으로 만든 피드백이에요.)"


# ================================================================ 코치 챗봇
CHAT_ACTIONS = ("replace", "move_last", "remove", "set_weight", "exclude", "add")


def coach_chat(message, history, routine, opt, logs, profile):
    """루틴을 받은 뒤 운동 중에 묻는 질문에 답한다.

    routine = 화면에 있는 현재 루틴 [{name, part, weight, reps, sets}]
    돌려주는 값 = {reply, actions:[...], source}
      actions 는 화면에서 버튼으로 바로 적용할 수 있는 루틴 변경 제안
        replace   : 종목 바꾸기       {type, target, exercise(새 종목 카드)}
        move_last : 뒤로 미루기       {type, target}
        remove    : 오늘은 빼기       {type, target}
        set_weight: 무게 바꾸기       {type, target, weight}
        exclude   : 앞으로 추천 안 하기 {type, target}  (내 헬스장에 없는 기구 등)
    """
    opt = opt or {"time": 45, "cond": "보통", "parts": [], "text": ""}
    pains = lib.pains_in_text(f'{opt.get("text", "")} {message}')
    pool = lib.candidates(profile, pains)
    pool_ids = {e["id"] for e in pool}
    names = [r["name"] for r in routine]
    parts = {r.get("part") for r in routine} | {a["part"] for a in lib.areas_in_text(message)} | {e["part"] for e in lib.exercises_in_text(message)}

    # 바꿀 후보: 루틴에 있는 부위 + 코어 (프롬프트를 짧게 유지)
    lines = []
    for ex in pool:
        if ex["part"] in parts or ex["part"] == "코어":
            w, _, _, _ = _suggest_weight(ex, logs, profile, opt.get("cond", "보통"))
            lines.append(f'{ex["id"]} | {ex["name"]} | {ex["part"]}/{ex["area"]} | {ex["equipment"]} | 권장 {w}kg{_pref_mark(ex, profile)}')

    routine_text = "\n".join(
        f'{i + 1}. {r["name"]} ({r.get("part", "")}' + (f'/{lib.find(r["name"])["area"]}, {", ".join(lib.find(r["name"])["muscles"])}' if lib.find(r["name"]) else "")
        + f') {r.get("weight", 0)}kg × {r.get("reps", 0)}회 × {r.get("sets", 0)}세트'
        + (f' / 넣은 이유: {r["note"]}' if r.get("note") else "")
        + (f' / 자세: {lib.find(r["name"])["cue"]}' if lib.find(r["name"]) else "")
        for i, r in enumerate(routine)
    ) or "(아직 루틴 없음)"
    convo = "\n".join(f'{"회원" if h.get("role") == "user" else "코치"}: {h.get("text", "")}' for h in history[-8:])

    prompt = f"""너는 헬스장에서 회원 옆에 있는 한국어 트레이너야. 회원이 운동 도중에 질문했어.

[회원 정보]
{_profile_text(profile)}

[오늘 루틴] (순서대로)
{routine_text}

[운동 선호]
{_prefs_text(profile)}

[오늘 처음 적은 상황] {opt.get("text") or "(없음)"}
[감지한 통증 부위] {", ".join(pains) or "없음"}

[바꿀 수 있는 종목] id | 이름 | 부위/세부 | 장비 | 권장 무게
{chr(10).join(lines)}

[지금까지 대화]
{convo or "(없음)"}

[회원 질문]
{message}

[답하는 법]
- 2~4문장, 차분한 존댓말. 느낌표·이모지·과장된 표현 없이.
- 다른 종목으로 바꿀 때는 ★선호 종목을 먼저 고려하고 ▽비선호 종목은 피해.
- 기구 자리가 없으면(잠깐 사용 중) 두 가지를 제안해: 같은 부위를 비슷하게 쓰는 다른 종목으로 바꾸기, 또는 그 종목을 뒤로 미루고 다음 종목 먼저 하기.
- 헬스장에 그 기구가 아예 없다고 하면 뒤로 미루기는 의미가 없어. 다른 종목으로 바꾸는 replace 와, 앞으로 추천하지 않는 exclude 를 함께 넣어.
- 통증을 말하면 그 종목을 빼거나 부담이 적은 종목으로 바꾸고, 통증이 계속되면 운동을 멈추라고 말해.
- 루틴을 바꾸자고 할 때는 actions 에 넣어. 회원이 버튼으로 바로 적용해.
  - replace: target 은 오늘 루틴의 종목 이름, to_id 는 반드시 [바꿀 수 있는 종목]의 id
  - move_last: target 을 루틴 맨 뒤로
  - remove: target 을 오늘 루틴에서 빼기
  - set_weight: target 의 무게를 weight(kg)로
  - exclude: target 을 앞으로 루틴에 추천하지 않기 (회원 헬스장에 없는 기구일 때)
  - add: to_id 종목을 루틴 맨 뒤에 추가 (target 은 비워 둬)
- 루틴을 바꿀 필요가 없는 질문(자세, 호흡, 휴식 등)이면 actions 는 빈 배열.
- "후면 어깨는 안 하나요?"처럼 루틴에 없는 부위나 종목을 물으면, 왜 빠졌는지(시간, 최근에 한 부위, 오늘 고른 부위, 통증 등) 솔직하게 말하고 그 부위 종목을 add 로 제안해. 시간이 빠듯하면 덜 중요한 고립 운동과 바꾸는 replace 도 함께 제안해.
- 루틴에 이미 그 부위를 쓰는 종목이 있으면 어떤 종목이 그 부위를 다루는지 알려 줘.
- "○○는 왜 하나요?"처럼 이유를 물으면 그 종목이 쓰는 부위·근육, 오늘 루틴에서의 역할(넣은 이유), 회원 목표와의 관계를 설명해. actions 는 빈 배열.
- 운동과 관계없는 질문이면 짧게 답하고 운동 이야기로 돌아와.

다음 JSON 형식으로만 답해:
{{"reply":"","actions":[{{"type":"replace","target":"","to_id":"","label":"버튼에 쓸 짧은 문구"}}]}}"""

    text, error = ask_ai(prompt, max_tokens=800, want_json=True, temperature=0.6)
    data = _extract_json(text)
    if data and data.get("reply"):
        actions = _check_actions(data.get("actions") or [], names, routine, pool_ids, logs, profile, opt)
        return {"reply": _plain(data["reply"]), "actions": actions, "source": "ai"}

    result = _rule_chat(message, routine, pool, logs, profile, opt)
    result["note"] = f"AI를 쓰지 못해 간단한 규칙으로 답했어요. {error or ''}".strip()
    return result


def _match_target(name, names):
    """'인클라인 덤벨' 처럼 줄여 말해도 오늘 루틴의 종목 이름을 찾는다."""
    if not name:
        return None
    key = str(name).replace(" ", "")
    for n in names:
        if n.replace(" ", "") == key:
            return n
    ex = lib.find(name)
    if ex and ex["name"] in names:
        return ex["name"]
    for n in names:
        if key in n.replace(" ", "") or n.replace(" ", "") in key:
            return n
    return None


def _check_actions(raw, names, routine, pool_ids, logs, profile, opt):
    """AI가 제안한 변경을 검증한다. 루틴에 없는 종목, 후보 밖 종목은 버린다."""
    actions = []
    in_routine = {lib.find(n)["id"] for n in names if lib.find(n)}
    for a in raw[:4]:
        if not isinstance(a, dict) or a.get("type") not in CHAT_ACTIONS:
            continue
        if a["type"] == "add":
            ex = lib.BY_ID.get(a.get("to_id")) or lib.find(a.get("to_id"))
            if not ex or ex["id"] not in pool_ids or ex["id"] in in_routine:
                continue
            card = _exercise_card(ex, {"sets": 3}, logs, profile, opt, pool_ids)
            card["note"] = "요청하셔서 추가한 종목이에요."
            actions.append({"type": "add", "exercise": card, "label": _plain(a.get("label")) or f"{ex['name']} 추가하기"})
            in_routine.add(ex["id"])
            continue
        target = _match_target(a.get("target"), names)
        if not target:
            continue
        cur = next(r for r in routine if r["name"] == target)
        if a["type"] == "replace":
            ex = lib.BY_ID.get(a.get("to_id")) or lib.find(a.get("to_id"))
            if not ex or ex["id"] not in pool_ids or ex["id"] in in_routine:
                continue
            card = _exercise_card(ex, {"sets": cur.get("sets"), "reps": cur.get("reps")}, logs, profile, opt, pool_ids)
            card["note"] = f"{target} 대신 하는 종목이에요."
            actions.append({"type": "replace", "target": target, "exercise": card,
                            "label": _plain(a.get("label")) or f"{target} → {ex['name']}"})
        elif a["type"] == "set_weight":
            w = _num(a.get("weight"), None, float)
            if w is None or w < 0:
                continue
            actions.append({"type": "set_weight", "target": target, "weight": w,
                            "label": _plain(a.get("label")) or f"{target} {w}kg으로"})
        else:
            default = {"move_last": f"{target} 뒤로 미루기", "remove": f"오늘은 {target} 빼기",
                       "exclude": f"앞으로 {target} 추천하지 않기"}[a["type"]]
            actions.append({"type": a["type"], "target": target, "label": _plain(a.get("label")) or default})
    return actions


def _ro(word):
    """받침에 맞춰 '로/으로'를 붙인다. 예) 레그프레스로, 덤벨 로우로, 핵 스쿼트로"""
    last = word[-1] if word else ""
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        return word + ("으로" if jong not in (0, 8) else "로")
    return word + "(으)로"


def _has_jong(word):
    last = (word or " ")[-1]
    return "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0


def _eun(w):
    return w + ("은" if _has_jong(w) else "는")


def _eul(w):
    return w + ("을" if _has_jong(w) else "를")


def _target_in_message(message, names):
    """질문에서 오늘 루틴의 종목을 찾는다. '펙덱', '인클라인 덤벨'처럼 일부만 말해도 찾는다."""
    msg = message.replace(" ", "")
    best, best_score = None, 0
    for n in names:
        ex = lib.find(n)
        for w in [n] + (ex["aliases"] if ex else []):
            if w.replace(" ", "") in msg:
                return n
        score = sum(len(tok) for tok in n.split() if len(tok) >= 2 and tok in msg)
        if score > best_score:
            best, best_score = n, score
    return best


WHY_RE = r"왜|이유|무슨 효과|어디에 좋|뭐가 좋|목적|효과가|어떤 운동"
MISSING_RE = r"안 ?하|안 ?해|없나|없어\?|없네|없어요\?|빠졌|빠진|안 들어|안 넣|추가|넣어|넣을|하고 싶|해도 (돼|되)|할 수 있|안 보여"
PAIN_RE = r"아프|아파|통증|불편|시큰|결리"


def _routine_minutes(routine):
    total = WARMUP_MIN
    for r in routine:
        ex = lib.find(r["name"]) or {}
        total += est_minutes({"sets": r.get("sets"), "reps": r.get("reps"), "equipment": ex.get("equipment"),
                              "rep_range": ex.get("rep_range", ""), "rest": 120 if ex.get("type") == "복합" else 60})
    return total


def _add_actions(new_ex, routine, logs, profile, opt, pool_ids, reason_label):
    """새 종목을 넣는 버튼: 맨 뒤에 추가 + (시간이 빠듯하면) 같은 부위 마지막 고립 운동과 바꾸기"""
    card = _exercise_card(new_ex, {"sets": 3}, logs, profile, opt, pool_ids)
    card["note"] = reason_label
    actions = [{"type": "add", "exercise": card, "label": f"{new_ex['name']} 추가하기"}]
    swap_target = None
    for r in reversed(routine):
        ex = lib.find(r["name"])
        if ex and ex["type"] == "고립" and (ex["part"] == new_ex["part"] or swap_target is None):
            swap_target = r["name"]
            if ex["part"] == new_ex["part"]:
                break
    over = _routine_minutes(routine) + est_minutes(card) > (opt.get("time") or 45) + 3
    same_part = swap_target and (lib.find(swap_target) or {}).get("part") == new_ex["part"]
    if swap_target and (same_part or over):
        actions.append({"type": "replace", "target": swap_target, "exercise": dict(card, note=f"{swap_target} 대신 하는 종목이에요."),
                        "label": f"{swap_target} 대신 넣기"})
    return actions, over, swap_target


def _why_not_in_pool(ex, profile, opt):
    """후보에 없는 종목이면 이유를 찾아 준다."""
    profile = profile or {}
    p = (profile.get("prefs") or {}).get(ex["id"]) or {}
    if ex["id"] in (profile.get("excluded") or []):
        return "추천하지 않는 종목으로 저장되어 있어요. 내 정보 탭에서 다시 켤 수 있어요."
    if p.get("pref") == "dislike" and (p.get("analysis") or {}).get("category") == "통증·불편":
        return f"전에 '{p.get('reason')}'라고 하셔서 추천에서 뺐어요."
    if ex["equipment"] not in lib.EQUIPMENT_BY_PLACE.get(profile.get("place"), lib.EQUIPMENT_BY_PLACE["헬스장"]):
        return f"운동 장소가 {_ro(profile.get('place') or '')} 되어 있어서 {ex['equipment']} 종목은 넣지 않았어요."
    if ex["level"] > lib.MAX_LEVEL.get(profile.get("experience"), 2):
        return f"숙련자용 종목이라 경력 {profile.get('experience') or '입문'} 단계에서는 추천하지 않았어요. 좋아요를 누르면 추천에 넣을게요."
    pains = lib.pain_areas(profile) | set(lib.pains_in_text(opt.get("text", "")))
    hit = pains & set(ex["avoid_if_pain"])
    if hit:
        return f"{', '.join(hit)}에 부담이 가는 종목이라 오늘은 뺐어요."
    return None


def _rule_question(message, target, routine, pool, logs, profile, opt):
    """'후면 어깨는 안 하나요?', '레그프레스도 넣어 줘', '랫풀다운은 왜 해요?' 같은 질문"""
    pool_ids = {e["id"] for e in pool}
    in_routine = {lib.find(r["name"])["id"] for r in routine if lib.find(r["name"])}
    asked = [e for e in lib.exercises_in_text(message) if e["id"] not in in_routine]
    areas = lib.areas_in_text(message)
    is_pain = re.search(PAIN_RE, message)
    wants_missing = re.search(MISSING_RE, message) and not is_pain and not re.search(r"자리|사용 ?중|기구가 없|헬스장에 없", message)

    # 1) 루틴에 없는 '종목'을 하고 싶어 할 때
    if asked and (wants_missing or re.search(WHY_RE, message)):
        ex = asked[0]
        if ex["id"] not in pool_ids:
            why = _why_not_in_pool(ex, profile, opt) or "오늘 조건에서는 후보에 없었어요."
            return {"reply": f"{_eun(ex['name'])} 오늘 루틴에 넣지 않았어요. {why}", "actions": [], "source": "rule"}
        actions, over, swap_target = _add_actions(ex, routine, logs, profile, opt, pool_ids, "요청하셔서 추가한 종목이에요.")
        tail = f" 지금 루틴에 더하면 가용 시간을 넘을 수 있어서, {swap_target} 대신 넣는 것도 방법이에요." if over and swap_target else ""
        return {"reply": f"{_eun(ex['name'])} {_eul(ex['area'])} 쓰는 {ex['type']} 운동이라 오늘 루틴에 넣어도 괜찮아요.{tail}",
                "actions": actions, "source": "rule"}

    # 2) 루틴에 없는 '부위'를 묻거나 원할 때 (예: 후면 어깨는 안 하나요?)
    if areas and (wants_missing or (re.search(WHY_RE, message) and not target)):
        want = areas[0]
        label = want["area"] or want["part"]
        covered = [r["name"] for r in routine if (lib.find(r["name"]) or {}).get("area" if want["area"] else "part") == (want["area"] or want["part"])]
        if covered:
            return {"reply": f"{_eun(label)} 오늘 루틴의 {', '.join(covered)}에서 다뤄요.", "actions": [], "source": "rule"}
        prefs = _prefs(profile)
        cands = [e for e in pool if e["id"] not in in_routine and e["part"] == want["part"] and (not want["area"] or e["area"] == want["area"])]
        cands.sort(key=lambda e: ({"like": 0, "dislike": 2}.get((prefs.get(e["id"]) or {}).get("pref"), 1),
                                  _last_of(logs, e["name"]) is None, e["level"]))
        if not cands:
            return {"reply": f"지금 조건(운동 장소, 통증, 추천하지 않는 종목)에서는 {label} 종목을 찾지 못했어요.", "actions": [], "source": "rule"}
        best = cands[0]
        parts_today = {(lib.find(r["name"]) or {}).get("part") for r in routine}
        if want["part"] in parts_today:
            why = f"{opt.get('time') or 45}분 안에 끝내려고 무게를 많이 다루는 종목을 먼저 넣다 보니 {label} 종목이 빠졌어요."
        else:
            why = f"오늘은 {', '.join(p for p in parts_today if p)} 위주로 짜서 {_eun(label)} 넣지 않았어요."
        actions, over, swap_target = _add_actions(best, routine, logs, profile, opt, pool_ids, f"{_eul(label)} 원하셔서 추가한 종목이에요.")
        tail = f" 시간이 빠듯하면 {swap_target} 대신 넣어도 돼요." if over and swap_target else ""
        return {"reply": f"{why} 원하시면 {_eul(best['name'])} 넣을 수 있어요.{tail}", "actions": actions, "source": "rule"}

    # 3) 루틴에 있는 종목을 왜 하는지
    if target and re.search(WHY_RE, message):
        ex = lib.find(target)
        cur = next((r for r in routine if r["name"] == target), {})
        if not ex:
            return {"reply": f"{_eun(target)} 직접 입력한 종목이라 정보가 없어요.", "actions": [], "source": "rule"}
        goal = (profile or {}).get("goal")
        goal_txt = {"근비대": "근육을 키우는 목표에 맞춰 8~12회로", "근력": "힘을 키우는 목표에 맞춰 적은 횟수로",
                    "다이어트": "다이어트 목표에 맞춰 횟수를 많게", "체력·건강": "체력 목표에 맞춰 적당한 횟수로"}.get(goal, "")
        note = cur.get("note") or ""
        reply = f"{_eun(target)} {ex['part']} 중 {_eul(ex['area'])} 주로 쓰는 {ex['type']} 운동이에요. 주로 {_eul(', '.join(ex['muscles']))} 써요."
        if note:
            reply += f" 오늘 루틴에서는 {note}"
        if goal_txt:
            reply += f" {goal_txt} 잡았어요."
        return {"reply": reply, "actions": [], "source": "rule"}
    return None


def _rule_chat(message, routine, pool, logs, profile, opt):
    """AI 없이 자주 나오는 질문(자리 없음, 무거움, 가벼움, 통증)만 처리한다."""
    names = [r["name"] for r in routine]
    target = _target_in_message(message, names)
    answer = _rule_question(message, target, routine, pool, logs, profile, opt)
    if answer:
        return answer
    if not target:
        return {"reply": "어떤 종목 이야기인지 알려 주세요. 예) 인클라인 덤벨프레스 자리가 없어요, 후면 어깨는 안 하나요?, 랫풀다운은 왜 해요?", "actions": [], "source": "rule"}

    cur = next(r for r in routine if r["name"] == target)
    ex = lib.find(target)
    pool_ids = {e["id"] for e in pool}
    in_routine = {lib.find(n)["id"] for n in names if lib.find(n)}

    def swap_action():
        if not ex:
            return None
        for alt in lib.similar(ex, pool, exclude_ids=in_routine, prefs=_prefs(profile)):
            card = _exercise_card(alt, {"sets": cur.get("sets"), "reps": cur.get("reps")}, logs, profile, opt, pool_ids)
            card["note"] = f"{target} 대신 하는 종목이에요."
            return {"type": "replace", "target": target, "exercise": card, "label": f"{_ro(alt['name'])} 바꾸기"}
        return None

    # 헬스장에 기구가 아예 없음 → 바꾸고, 앞으로 추천하지 않기
    if re.search(r"(기구|머신|헬스장|우리).{0,12}(없|안 보|안보)|없는 기구|기구가 없", message) and not re.search(r"자리", message):
        swap = swap_action()
        actions = [a for a in [swap] if a] + [{"type": "exclude", "target": target, "label": f"앞으로 {target} 추천하지 않기"}]
        alt_txt = f'{_ro(swap["exercise"]["name"])} 바꿔서 하세요.' if swap else "오늘은 이 종목을 빼고 진행하세요."
        return {"reply": f"헬스장에 {target} 기구가 없다면 {alt_txt} 아래 버튼으로 앞으로의 추천에서도 뺄 수 있어요.", "actions": actions, "source": "rule"}

    # 잠깐 자리가 없음 → 바꾸거나 뒤로 미루기
    if re.search(r"자리|사용 ?중|쓰고 있|없어|비어|차 있|기다", message):
        swap = swap_action()
        actions = [a for a in [swap] if a] + [{"type": "move_last", "target": target, "label": f"{target} 맨 뒤로 미루기"}]
        alt_txt = f' 비슷한 부위를 쓰는 {_ro(swap["exercise"]["name"])} 바꾸거나,' if swap else ""
        return {"reply": f"{target} 자리가 비지 않았다면{alt_txt} 순서를 뒤로 미루고 다음 종목을 먼저 해도 괜찮아요.", "actions": actions, "source": "rule"}

    if re.search(r"무거|힘들|안 올라|못 들", message):
        w = round(max(0, cur.get("weight", 0) * 0.9) / 2.5) * 2.5
        return {"reply": f"자세가 무너질 정도라면 무게를 10% 정도 낮춰서 횟수를 채우는 게 좋아요.",
                "actions": [{"type": "set_weight", "target": target, "weight": w, "label": f"{target} {w:g}kg으로"}], "source": "rule"}

    if re.search(r"가벼|쉬워|쉽", message):
        inc = ex["increment"] if ex else 2.5
        w = cur.get("weight", 0) + inc
        return {"reply": f"목표 횟수를 여유 있게 채웠다면 다음 세트부터 {inc}kg 올려 보세요.",
                "actions": [{"type": "set_weight", "target": target, "weight": w, "label": f"{target} {w:g}kg으로"}], "source": "rule"}

    if lib.pains_in_text(message) or re.search(r"아프|아파|통증", message):
        return {"reply": "통증이 있으면 그 종목은 오늘 멈추는 게 좋아요. 계속 아프면 운동을 중단하고 전문가와 상담해 주세요.",
                "actions": [{"type": "remove", "target": target, "label": f"오늘은 {target} 빼기"}], "source": "rule"}

    if ex:
        return {"reply": f"{target} 자세 팁: {ex['cue']}", "actions": [], "source": "rule"}
    return {"reply": "AI 연결 없이는 자리 없음, 무게 조절, 통증 질문만 답할 수 있어요.", "actions": [], "source": "rule"}
