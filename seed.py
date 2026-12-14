"""발표/시연용 예시 기록 넣기 (실제로 사용할 때는 실행하지 마세요)

실행: python seed.py 아이디      (먼저 웹사이트에서 그 아이디로 회원가입)
최근 2주치 가짜 운동 기록이 들어가서 주간 현황 그래프를 바로 보여 줄 수 있다.
실제로 쓸 때는 처음 사용 안내 3단계나 '내 정보 > 모든 운동 기록 지우기'로 지울 수 있다.
"""
from datetime import date, timedelta

import database
from exercise_library import part_of

EXAMPLES = [
    # (며칠 전, 종목, 무게, 횟수, 세트, 체감)
    (1, "스쿼트", 60, 8, 4, "힘듦"), (1, "레그프레스", 120, 12, 3, "적당"), (1, "레그컬", 35, 12, 3, "적당"),
    (3, "벤치프레스", 50, 10, 4, "쉬움"), (3, "인클라인 덤벨프레스", 16, 10, 3, "적당"), (3, "케이블 푸시다운", 20, 12, 3, "적당"),
    (4, "랫풀다운", 45, 10, 4, "적당"), (4, "바벨 로우", 40, 10, 3, "힘듦"), (4, "바벨 컬", 20, 12, 3, "쉬움"),
    (6, "벤치프레스", 50, 10, 4, "적당"), (6, "딥스", 0, 10, 3, "힘듦"),
    (9, "스쿼트", 60, 8, 4, "힘듦"), (10, "벤치프레스", 47.5, 10, 4, "적당"), (13, "벤치프레스", 47.5, 8, 4, "힘듦"),
]

if __name__ == "__main__":
    import sys

    database.init_db()
    if len(sys.argv) < 2:
        sys.exit("사용법: python seed.py 아이디")
    uid = database.find_user_id(sys.argv[1].lower())
    if not uid:
        sys.exit(f"'{sys.argv[1]}' 회원이 없어요. 웹사이트에서 먼저 회원가입해 주세요.")
    for back, name, w, r, s, feel in EXAMPLES:
        d = (date.today() - timedelta(days=back)).isoformat()
        database.add_log(uid, d, name, part_of(name), w, r, s, feel)
    print(f"{sys.argv[1]} 계정에 예시 기록 {len(EXAMPLES)}개를 넣었어요.")
