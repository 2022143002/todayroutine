"""회원가입·로그인과 계정별 데이터 분리"""
from conftest import make_user


def test_login_required(client):
    assert client.get("/api/logs").status_code == 401
    assert client.post("/api/routine", json={}).status_code == 401


def test_signup_rules(client):
    assert client.post("/api/auth/signup", json={"username": "A!", "password": "pass1234!"}).status_code == 400
    assert client.post("/api/auth/signup", json={"username": "abcd", "password": "short"}).status_code == 400
    assert client.post("/api/auth/signup", json={"username": "abcd", "password": "pass1234!"}).status_code == 201
    other = client.application.test_client()
    assert other.post("/api/auth/signup", json={"username": "abcd", "password": "pass1234!"}).status_code == 409


def test_records_are_separated():
    a, b = make_user("alice"), make_user("bobby")
    a.post("/api/logs", json={"name": "벤치프레스", "weight": 50, "reps": 10, "sets": 3})
    a_logs = a.get("/api/logs").json
    assert len(a_logs) == 1 and b.get("/api/logs").json == []
    # B가 A의 기록 번호로 지우려 해도 지워지지 않는다
    assert b.delete(f"/api/logs/{a_logs[0]['id']}").status_code == 404
    b.delete("/api/logs")
    assert len(a.get("/api/logs").json) == 1


def test_logout_and_lockout(user):
    user.post("/api/auth/logout")
    assert user.get("/api/logs").status_code == 401
    for _ in range(5):
        assert user.post("/api/auth/login", json={"username": "tester", "password": "wrong"}).status_code == 401
    r = user.post("/api/auth/login", json={"username": "tester", "password": "pass1234!"})
    assert r.status_code == 429  # 5번 틀리면 잠깐 잠김


def test_password_change_and_delete(user):
    assert user.post("/api/auth/password", json={"old": "nope", "new": "newpass99"}).status_code == 400
    assert user.post("/api/auth/password", json={"old": "pass1234!", "new": "newpass99"}).status_code == 200
    assert user.post("/api/auth/delete", json={"password": "newpass99"}).status_code == 200
    assert user.get("/api/logs").status_code == 401
