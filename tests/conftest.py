"""테스트 공통 준비

- 테스트마다 빈 임시 DB를 쓴다. 진짜 todayroutine.db 는 건드리지 않는다.
- AI 호출은 막아 둔다. 인터넷이나 API 키 없이도 테스트가 돌고, 기본 규칙 로직을 검사한다.
  AI 답변을 흉내 내야 하는 테스트는 fake_ai 로 원하는 답을 넣는다.
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["TODAYROUTINE_DB"] = str(ROOT / "tests" / "_import.db")  # app 을 불러올 때 만드는 DB
os.environ.pop("DATABASE_URL", None)  # 진짜 배포 DB 를 건드리지 않게

import ai_coach  # noqa: E402
import database  # noqa: E402
from app import app as flask_app  # noqa: E402


# PostgreSQL 로도 시험하려면: TEST_DATABASE_URL=postgresql://... python -m pytest
PG_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    if PG_URL:
        monkeypatch.setattr(database, "DATABASE_URL", PG_URL)
        database.init_db()
        with database.get_conn() as conn:
            conn.execute("TRUNCATE ai_usage, workouts, logs, profiles, users RESTART IDENTITY CASCADE")
    else:
        monkeypatch.setattr(database, "DATABASE_URL", "")
        monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
        database.init_db()
    monkeypatch.setattr(ai_coach, "ask_ai", lambda prompt, **kw: (None, "테스트에서는 AI를 쓰지 않아요."))
    import app as app_module
    app_module._FAILS.clear()
    yield


@pytest.fixture
def fake_ai(monkeypatch):
    """fake_ai(답변 dict) → 다음 AI 호출이 그 답을 돌려준다. 보낸 프롬프트는 .prompts 에 쌓인다."""
    class Fake:
        prompts = []

        def __call__(self, answer):
            def ask(prompt, **kw):
                Fake.prompts.append(prompt)
                return json.dumps(answer, ensure_ascii=False), None
            monkeypatch.setattr(ai_coach, "ask_ai", ask)
    return Fake()


PROFILE = {"height": 175, "weight": 70, "age": 23, "sex": "남", "experience": "초급",
           "goal": "근비대", "place": "헬스장", "days_per_week": 4}


@pytest.fixture
def client():
    return flask_app.test_client()


@pytest.fixture
def user(client):
    """회원가입 + 내 정보까지 입력한 로그인 상태의 클라이언트"""
    r = client.post("/api/auth/signup", json={"username": "tester", "password": "pass1234!"})
    assert r.status_code == 201
    assert client.put("/api/profile", json=PROFILE).status_code == 200
    return client


def make_user(name, profile=None):
    c = flask_app.test_client()
    assert c.post("/api/auth/signup", json={"username": name, "password": "pass1234!"}).status_code == 201
    c.put("/api/profile", json=profile or PROFILE)
    return c
