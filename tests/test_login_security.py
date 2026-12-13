"""Login throttling against a disposable SQLite database."""

import pytest

from app import create_app
from app.db import get_db, seed_db


IP = "192.0.2.10"
OTHER_IP = "192.0.2.20"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("CAMPUSSECURE_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("CAMPUSSECURE_TELEGRAM_CHAT_ID", raising=False)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "DATABASE": str(tmp_path / "login.sqlite3"),
        "LAB_MODE": "secure",
    })
    with app.app_context():
        seed_db()
    return app


def login(client, ip=IP, password="wrong-test-password", forwarded=None):
    address = {"REMOTE_ADDR": ip}
    client.get("/login", environ_overrides=address)
    with client.session_transaction() as session:
        token = session["csrf_token"]
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    return client.post(
        "/login",
        data={"username": "alice", "password": password, "csrf_token": token},
        environ_overrides=address,
        headers=headers,
    )


def test_fifth_failed_login_starts_block(app):
    client = app.test_client()
    for _ in range(4):
        assert login(client).status_code == 200

    blocked = login(client)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "120"
    assert login(client, password="Student123!").status_code == 429


def test_block_uses_peer_address_and_leaves_other_ip_unblocked(app):
    first_client = app.test_client()
    second_client = app.test_client()
    for attempt in range(4):
        assert login(first_client, forwarded=f"203.0.113.{attempt + 1}").status_code == 200

    assert login(first_client, forwarded=OTHER_IP).status_code == 429
    assert login(second_client, OTHER_IP, "Student123!", forwarded=IP).status_code == 302


def test_block_expires_and_configured_duration_is_persisted(app, monkeypatch):
    from app import login_security

    clock = [1000.0]
    monkeypatch.setattr(login_security, "time", lambda: clock[0])
    app.config.update(LOGIN_MAX_FAILURES=2, LOGIN_BLOCK_SECONDS=17)
    client = app.test_client()

    assert login(client).status_code == 200
    blocked = login(client)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "17"
    with app.app_context():
        block = get_db().execute(
            "SELECT ip, failed_attempts, blocked_at, blocked_until FROM login_blocks"
        ).fetchone()
        assert tuple(block) == (IP, 2, 1000.0, 1017.0)

    clock[0] = 1016.0
    assert login(client, password="Student123!").headers["Retry-After"] == "1"
    clock[0] = 1017.0
    assert login(client, password="Student123!").status_code == 302


def test_failures_are_counted_in_a_rolling_window(app, monkeypatch):
    from app import login_security

    clock = [1000.0]
    monkeypatch.setattr(login_security, "time", lambda: clock[0])
    app.config.update(LOGIN_MAX_FAILURES=3, LOGIN_WINDOW_SECONDS=10)
    client = app.test_client()

    assert login(client).status_code == 200
    clock[0] = 1009.0
    assert login(client).status_code == 200
    clock[0] = 1010.0
    assert login(client).status_code == 200
    assert login(client).status_code == 429


def test_telegram_failure_keeps_one_alert_and_login_available(app, monkeypatch, caplog):
    from app import login_security

    monkeypatch.setenv("CAMPUSSECURE_TELEGRAM_BOT_TOKEN", "test:bot")
    monkeypatch.setenv("CAMPUSSECURE_TELEGRAM_CHAT_ID", "fictional-chat")
    configured = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "DATABASE": app.config["DATABASE"],
        "LAB_MODE": "secure",
        "LOGIN_MAX_FAILURES": 2,
        "LOGIN_BLOCK_SECONDS": 12,
    })
    clock = [1000.0]
    monkeypatch.setattr(login_security, "time", lambda: clock[0])
    requests = []

    def telegram_unavailable(self, method, path, body, headers):
        requests.append((method, body))
        raise OSError("test:bot")

    monkeypatch.setattr(login_security.HTTPSConnection, "request", telegram_unavailable)
    client = configured.test_client()
    assert login(client).status_code == 200
    assert login(client).status_code == 429
    assert login(client).status_code == 429
    assert requests == []

    result = configured.test_cli_runner().invoke(args=["flush-login-alerts"])
    assert result.exit_code == 0, result.output
    assert "remains queued" in result.output
    assert len(requests) == 1
    method, notification = requests[0]
    assert method == "POST"
    assert IP.encode() in notification
    assert b"failed attempts 2, duration 12 seconds" in notification
    with configured.app_context():
        alerts = get_db().execute("SELECT telegram_pending FROM login_blocks").fetchall()
        assert [row[0] for row in alerts] == [1]

    assert caplog.text.count("login_block_started") == 1
    assert "failed_attempts=2 block_seconds=12" in caplog.text
    assert "test:bot" not in caplog.text + result.output
    assert "wrong-test-password" not in caplog.text

    assert login(configured.test_client(), OTHER_IP, "Student123!").status_code == 302
    clock[0] = 1012.0
    assert login(client, password="Student123!").status_code == 302


def test_block_is_login_post_only(app):
    client = app.test_client()
    app.config["LOGIN_MAX_FAILURES"] = 1
    assert login(client).status_code == 429
    address = {"REMOTE_ADDR": IP}

    assert client.get("/login", environ_overrides=address).status_code == 200
    assert client.get("/", environ_overrides=address).status_code == 302
    assert client.post("/login", environ_overrides=address).status_code == 429


def test_pending_alert_is_delivered_once_after_recovery(app, monkeypatch):
    import io

    from app import login_security

    app.config.update(
        LOGIN_MAX_FAILURES=1, TELEGRAM_BOT_TOKEN="fake:token", TELEGRAM_CHAT_ID="fake-chat",
    )
    messages = []

    def capture_message(self, method, path, body, headers):
        messages.append(body)

    class TelegramResponse(io.BytesIO):
        status = 200

    monkeypatch.setattr(login_security.HTTPSConnection, "request", capture_message)
    monkeypatch.setattr(
        login_security.HTTPSConnection, "getresponse",
        lambda self: TelegramResponse(b'{"ok":true}'),
    )
    assert login(app.test_client()).status_code == 429
    runner = app.test_cli_runner()
    result = runner.invoke(args=["flush-login-alerts"])
    assert result.exit_code == 0, result.output
    assert "delivered: 1" in result.output
    assert "delivered: 0" in runner.invoke(args=["flush-login-alerts"]).output
    assert len(messages) == 1


def test_concurrent_failures_create_one_block_and_one_alert(app):
    from concurrent.futures import ThreadPoolExecutor

    app.config.update(
        LOGIN_MAX_FAILURES=2, TELEGRAM_BOT_TOKEN="fake:token", TELEGRAM_CHAT_ID="fake-chat",
    )

    def failed_login(_):
        return login(app.test_client()).status_code

    with ThreadPoolExecutor(max_workers=4) as executor:
        statuses = sorted(executor.map(failed_login, range(4)))
    assert statuses == [200, 429, 429, 429]
    with app.app_context():
        blocks = get_db().execute(
            "SELECT ip, failed_attempts, telegram_pending FROM login_blocks"
        ).fetchall()
    assert [tuple(row) for row in blocks] == [(IP, 2, 1)]


def test_systemd_credentials_load_without_environment_secrets(tmp_path, monkeypatch):
    monkeypatch.delenv("CAMPUSSECURE_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("CAMPUSSECURE_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    (tmp_path / "telegram-token").write_text("fake:systemd-token\n", encoding="utf-8")
    (tmp_path / "telegram-chat-id").write_text("fake-chat\n", encoding="utf-8")

    app = create_app({"DATABASE": str(tmp_path / "test.sqlite3"), "LAB_MODE": "secure"})

    assert app.config["TELEGRAM_BOT_TOKEN"] == "fake:systemd-token"
    assert app.config["TELEGRAM_CHAT_ID"] == "fake-chat"


def test_periodic_flush_is_quiet_when_queue_is_empty(app, monkeypatch):
    from app import login_security

    app.config.update(TELEGRAM_BOT_TOKEN="fake:token", TELEGRAM_CHAT_ID="fake-chat")

    def no_network(*args, **kwargs):
        pytest.fail("An empty queue must not make a network request")

    monkeypatch.setattr(login_security.HTTPSConnection, "request", no_network)
    result = app.test_cli_runner().invoke(args=["flush-login-alerts", "--quiet-if-empty"])

    assert result.exit_code == 0, result.output
    assert result.output == ""
