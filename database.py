"""데이터베이스: 회원, 운동 기록, 내 정보(프로필), 운동 끝 기록(만족도·실제 시간), AI 사용 횟수

두 가지 데이터베이스를 지원한다.
- 내 컴퓨터: SQLite 파일 (todayroutine.db). 따로 설치할 것이 없다.
- Replit 배포: PostgreSQL. 환경변수 DATABASE_URL 이 있으면 자동으로 PostgreSQL 을 쓴다.
  (Replit 배포 서버는 재시작하면 파일이 사라질 수 있어서 SQLite 파일 대신 PostgreSQL 에 저장한다)

SQL 은 SQLite 형식(? 자리표시자)으로 쓰고, PostgreSQL 일 때는 _PgConn 이 %s 로 바꿔서 실행한다.
모든 기록과 내 정보는 user_id 로 회원마다 나뉘어 저장된다.
조회·삭제 함수도 항상 user_id 를 함께 받아서, 다른 회원의 기록에는 손댈 수 없다.
"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

# 테스트할 때는 TODAYROUTINE_DB 환경변수로 다른 파일을 쓴다 (진짜 기록을 건드리지 않게)
DB_PATH = Path(os.getenv("TODAYROUTINE_DB") or Path(__file__).parent / "todayroutine.db")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

PARTS = ["가슴", "등", "하체", "어깨", "팔", "코어"]


def using_postgres():
    return DATABASE_URL.startswith(("postgres://", "postgresql://"))


class _PgConn:
    """psycopg 연결을 sqlite3 처럼 쓰게 해 주는 얇은 껍데기 (? → %s)"""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=()):
        return self.conn.execute(sql.replace("?", "%s"), params)


@contextmanager
def get_conn():
    """with get_conn() as conn: ... 블록이 끝나면 저장(commit)하고 연결을 닫는다. 오류가 나면 되돌린다."""
    if using_postgres():
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        conn = _PgConn(raw)
    else:
        raw = sqlite3.connect(DB_PATH)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        conn = raw
    try:
        yield conn
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def _insert(conn, sql, params):
    """INSERT 하고 새 행의 id 를 돌려준다."""
    if using_postgres():
        return conn.execute(sql + " RETURNING id", params).fetchone()["id"]
    return conn.execute(sql, params).lastrowid


def _is_duplicate(err):
    if isinstance(err, sqlite3.IntegrityError):
        return True
    try:
        import psycopg
        return isinstance(err, psycopg.errors.UniqueViolation)
    except ImportError:
        return False


def _now():
    return int(time.time() * 1000)


# ================================================================ 테이블 만들기
def init_db():
    """앱을 켤 때 테이블을 만들고, 예전 버전 DB면 구조를 바꾼다."""
    if using_postgres():
        _init_postgres()
    else:
        _init_sqlite()


def _init_postgres():
    with get_conn() as conn:
        # 배포 서버는 프로세스 여러 개(gunicorn worker)가 동시에 켜진다. 한 번에 하나만 테이블을 만들게 잠근다.
        conn.execute("SELECT pg_advisory_xact_lock(20261130)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            BIGSERIAL PRIMARY KEY,
                username      TEXT   NOT NULL UNIQUE,
                password_hash TEXT   NOT NULL,
                created_at    BIGINT NOT NULL
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id          BIGSERIAL PRIMARY KEY,
                user_id     BIGINT REFERENCES users(id) ON DELETE CASCADE,
                date        TEXT    NOT NULL,
                name        TEXT    NOT NULL,
                part        TEXT    NOT NULL,
                weight      DOUBLE PRECISION NOT NULL DEFAULT 0,
                reps        INTEGER NOT NULL DEFAULT 0,
                sets        INTEGER NOT NULL DEFAULT 1,
                feel        TEXT    NOT NULL DEFAULT '적당',
                created_at  BIGINT  NOT NULL,
                sets_detail TEXT
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_user ON logs(user_id, date)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                user_id    BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                data       TEXT   NOT NULL,
                updated_at BIGINT NOT NULL
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workouts (
                id              BIGSERIAL PRIMARY KEY,
                user_id         BIGINT REFERENCES users(id) ON DELETE CASCADE,
                date            TEXT    NOT NULL,
                title           TEXT    NOT NULL DEFAULT '',
                planned_minutes DOUBLE PRECISION,
                actual_minutes  DOUBLE PRECISION,
                rating          INTEGER,
                tags            TEXT,
                comment         TEXT    NOT NULL DEFAULT '',
                created_at      BIGINT  NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_workouts_user ON workouts(user_id, date)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ai_usage (
                user_id BIGINT REFERENCES users(id) ON DELETE CASCADE,
                day     TEXT    NOT NULL,
                count   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, day)
            )""")


def _init_sqlite():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT    NOT NULL UNIQUE,   -- 로그인 아이디 (영문 소문자·숫자·_)
                password_hash TEXT    NOT NULL,          -- 비밀번호는 원문이 아니라 해시만 저장
                created_at    INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
                date       TEXT    NOT NULL,   -- 2026-10-12
                name       TEXT    NOT NULL,   -- 벤치프레스
                part       TEXT    NOT NULL,   -- 가슴/등/하체/어깨/팔/코어
                weight     REAL    NOT NULL DEFAULT 0,
                reps       INTEGER NOT NULL DEFAULT 0,
                sets       INTEGER NOT NULL DEFAULT 1,
                feel       TEXT    NOT NULL DEFAULT '적당',  -- 쉬움/적당/힘듦
                created_at INTEGER NOT NULL
            )
            """
        )
        # 예전 버전(로그인 없음)의 logs 테이블에는 user_id 칸이 없다 → 추가
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(logs)")}
        if "user_id" not in cols:
            conn.execute("ALTER TABLE logs ADD COLUMN user_id INTEGER REFERENCES users(id)")
        if "sets_detail" not in cols:
            # 세트별 기록 [{"weight": 50, "reps": 10}, ...] 을 JSON 글자로 저장 (없으면 NULL)
            conn.execute("ALTER TABLE logs ADD COLUMN sets_detail TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_user ON logs(user_id, date)")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                data       TEXT    NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        # 루틴 하나를 끝낼 때마다 한 줄: 예상·실제 시간과 만족도 평가
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS workouts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
                date            TEXT    NOT NULL,
                title           TEXT    NOT NULL DEFAULT '',   -- 가슴·팔 4종목
                planned_minutes REAL,                          -- 한 세트 기준 예상 시간 (워밍업 제외)
                actual_minutes  REAL,                          -- 첫 세트 완료 ~ 기록 저장
                rating          INTEGER,                       -- 1~5, 평가 전이면 NULL
                tags            TEXT,                          -- ["너무 힘들었어요", ...] JSON
                comment         TEXT    NOT NULL DEFAULT '',
                created_at      INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_workouts_user ON workouts(user_id, date)")
        # 회원별 하루 AI 호출 횟수
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_usage (
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                day     TEXT    NOT NULL,
                count   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, day)
            )
            """
        )


# ================================================================ 회원
def create_user(username, password):
    """회원을 만들고 id 를 돌려준다. 이미 있는 아이디면 None"""
    try:
        with get_conn() as conn:
            user_id = _insert(
                conn,
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, generate_password_hash(password), _now()),
            )
    except Exception as e:
        if _is_duplicate(e):
            return None
        raise
    if not using_postgres():
        _adopt_legacy_data(user_id)
    return user_id


def check_user(username, password):
    """아이디·비밀번호가 맞으면 회원 id, 틀리면 None"""
    with get_conn() as conn:
        row = conn.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,)).fetchone()
    if row and check_password_hash(row["password_hash"], password):
        return row["id"]
    return None


def find_user_id(username):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    return row["id"] if row else None


def get_user(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT id, username, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def change_password(user_id, old_password, new_password):
    with get_conn() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or not check_password_hash(row["password_hash"], old_password):
            return False
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_password), user_id))
    return True


def delete_user(user_id):
    with get_conn() as conn:
        for table in ("logs", "profiles", "workouts", "ai_usage"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def _adopt_legacy_data(user_id):
    """로그인 기능이 생기기 전에 쌓인 기록·내 정보는 처음 가입한 회원에게 넘겨준다. (SQLite 만 해당)"""
    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] != 1:
            return
        conn.execute("UPDATE logs SET user_id = ? WHERE user_id IS NULL", (user_id,))
        has_old = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'profile'"
        ).fetchone()
        if has_old:
            old = conn.execute("SELECT data, updated_at FROM profile WHERE id = 1").fetchone()
            if old:
                conn.execute(
                    "INSERT OR IGNORE INTO profiles (user_id, data, updated_at) VALUES (?, ?, ?)",
                    (user_id, old["data"], old["updated_at"]),
                )
            conn.execute("DROP TABLE profile")


# ================================================================ 내 정보
def get_profile(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT data FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def save_profile(user_id, data):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO profiles (user_id, data, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (user_id, json.dumps(data, ensure_ascii=False), _now()),
        )


# ================================================================ 운동 기록
def list_logs(user_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM logs WHERE user_id = ? ORDER BY date DESC, created_at DESC", (user_id,)
        ).fetchall()
    return [
        {
            "id": r["id"],
            "date": r["date"],
            "name": r["name"],
            "part": r["part"],
            "weight": r["weight"],
            "reps": r["reps"],
            "sets": r["sets"],
            "feel": r["feel"],
            "detail": json.loads(r["sets_detail"]) if r["sets_detail"] else None,
            "createdAt": r["created_at"],
        }
        for r in rows
    ]


def add_log(user_id, date, name, part, weight, reps, sets, feel, detail=None):
    with get_conn() as conn:
        return _insert(
            conn,
            "INSERT INTO logs (user_id, date, name, part, weight, reps, sets, feel, created_at, sets_detail) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, date, name, part, weight, reps, sets, feel, _now(),
             json.dumps(detail, ensure_ascii=False) if detail else None),
        )


def delete_log(user_id, log_id):
    """내 기록만 지운다. 다른 회원의 기록 번호를 보내도 지워지지 않는다."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM logs WHERE id = ? AND user_id = ?", (log_id, user_id))
        return cur.rowcount > 0


def delete_all_logs(user_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM workouts WHERE user_id = ?", (user_id,))
        cur = conn.execute("DELETE FROM logs WHERE user_id = ?", (user_id,))
        return cur.rowcount


# ================================================================ 운동 끝 기록 (만족도·실제 시간)
def _workout_row(r):
    return {
        "id": r["id"], "date": r["date"], "title": r["title"],
        "planned_minutes": r["planned_minutes"], "actual_minutes": r["actual_minutes"],
        "rating": r["rating"], "tags": json.loads(r["tags"]) if r["tags"] else [],
        "comment": r["comment"], "createdAt": r["created_at"],
    }


def add_workout(user_id, date, title, planned_minutes=None, actual_minutes=None):
    with get_conn() as conn:
        return _insert(
            conn,
            "INSERT INTO workouts (user_id, date, title, planned_minutes, actual_minutes, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, date, title, planned_minutes, actual_minutes, _now()),
        )


def rate_workout(user_id, workout_id, rating, tags, comment):
    """내 운동에만 평가를 남긴다. 없거나 남의 운동이면 False"""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE workouts SET rating = ?, tags = ?, comment = ? WHERE id = ? AND user_id = ?",
            (rating, json.dumps(tags, ensure_ascii=False), comment, workout_id, user_id),
        )
        return cur.rowcount > 0


def list_workouts(user_id, limit=60):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM workouts WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit)
        ).fetchall()
    return [_workout_row(r) for r in rows]


# ================================================================ AI 사용 횟수
def ai_count(user_id, day):
    with get_conn() as conn:
        row = conn.execute("SELECT count FROM ai_usage WHERE user_id = ? AND day = ?", (user_id, day)).fetchone()
    return row["count"] if row else 0


def ai_use(user_id, day):
    """오늘 사용 횟수를 1 올리고 올린 뒤의 횟수를 돌려준다."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO ai_usage (user_id, day, count) VALUES (?, ?, 1) "
            "ON CONFLICT(user_id, day) DO UPDATE SET count = ai_usage.count + 1",
            (user_id, day),
        )
        return conn.execute("SELECT count FROM ai_usage WHERE user_id = ? AND day = ?", (user_id, day)).fetchone()["count"]


def ai_total(day):
    """오늘 사이트 전체 AI 사용 횟수"""
    with get_conn() as conn:
        row = conn.execute("SELECT COALESCE(SUM(count), 0) AS n FROM ai_usage WHERE day = ?", (day,)).fetchone()
    return int(row["n"])
