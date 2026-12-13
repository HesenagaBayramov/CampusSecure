"""SQLite-backed login throttling and deferred Telegram notifications."""

import json
import os
from http.client import HTTPSConnection, HTTPException
from ipaddress import ip_address
from math import ceil
from pathlib import Path
from time import time
from urllib.parse import quote

import click
from flask import current_app, make_response, render_template, request
from flask.cli import with_appcontext

from .db import get_db


def telegram_setting(environment_key, credential_name):
    """Read the existing environment setting or the systemd credential file."""
    value = os.environ.get(environment_key, "").strip()
    credential_dir = os.environ.get("CREDENTIALS_DIRECTORY")
    if value or not credential_dir:
        return value
    try:
        return (Path(credential_dir) / credential_name).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def login_ip():
    # In the direct Host-only setup, REMOTE_ADDR is the socket peer.
    try:
        return str(ip_address(request.remote_addr))
    except ValueError:
        return "unknown"


def _remaining_block(connection, ip, now):
    block = connection.execute(
        "SELECT blocked_until FROM login_blocks "
        "WHERE ip = ? AND blocked_until > ? ORDER BY blocked_until DESC LIMIT 1",
        (ip, now),
    ).fetchone()
    return ceil(block["blocked_until"] - now) if block else 0


def active_login_block():
    return _remaining_block(get_db(), login_ip(), time())


def login_block_response(seconds):
    response = make_response(render_template(
        "errors/error.html",
        code=429,
        heading="Too Many Requests",
        message="Too many failed sign-in attempts. Try again when the temporary block ends.",
    ), 429)
    response.headers["Retry-After"] = str(seconds)
    response.headers["Cache-Control"] = "no-store"
    return response


def record_failed_login():
    ip = login_ip()
    config = current_app.config
    connection = get_db()
    duration = config["LOGIN_BLOCK_SECONDS"]
    with connection:
        # Serialize the count and block transition across processes using this DB.
        connection.execute("BEGIN IMMEDIATE")
        now = time()
        remaining = _remaining_block(connection, ip, now)
        if remaining:
            return remaining

        cutoff = now - config["LOGIN_WINDOW_SECONDS"]
        connection.execute("DELETE FROM login_failures WHERE attempted_at <= ?", (cutoff,))
        connection.execute(
            "INSERT INTO login_failures (ip, attempted_at) VALUES (?, ?)", (ip, now)
        )
        failures = connection.execute(
            "SELECT COUNT(*) FROM login_failures WHERE ip = ?", (ip,)
        ).fetchone()[0]
        if failures < config["LOGIN_MAX_FAILURES"]:
            return 0

        connection.execute(
            "INSERT INTO login_blocks (ip, failed_attempts, blocked_at, blocked_until, telegram_pending) "
            "VALUES (?, ?, ?, ?, ?)",
            (ip, failures, now, now + duration, bool(
                config["TELEGRAM_BOT_TOKEN"] and config["TELEGRAM_CHAT_ID"]
            )),
        )
        connection.execute("DELETE FROM login_failures WHERE ip = ?", (ip,))

    current_app.logger.warning(
        "login_block_started ip=%s failed_attempts=%d block_seconds=%d",
        ip, failures, duration,
    )
    return duration


def _claim_alert(connection):
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        now = time()
        alert = connection.execute(
            "SELECT id, ip, failed_attempts, blocked_at, blocked_until FROM login_blocks "
            "WHERE telegram_pending = 1 AND telegram_lease_until <= ? ORDER BY id LIMIT 1",
            (now,),
        ).fetchone()
        if alert is None:
            return None, None
        lease_until = now + 60
        connection.execute(
            "UPDATE login_blocks SET telegram_lease_until = ? WHERE id = ?",
            (lease_until, alert["id"]),
        )
    return alert, lease_until


def _send_telegram(token, chat_id, alert):
    duration = round(alert["blocked_until"] - alert["blocked_at"])
    body = json.dumps({
        "chat_id": chat_id,
        "text": f"CampusSecure login block: IP {alert['ip']}, "
        f"failed attempts {alert['failed_attempts']}, duration {duration} seconds.",
    }).encode("utf-8")
    connection = HTTPSConnection("api.telegram.org", timeout=5)
    try:
        connection.request(
            "POST", "/bot" + quote(token, safe=":") + "/sendMessage",
            body=body, headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return False
        result = json.loads(response.read(65536))
        return isinstance(result, dict) and result.get("ok") is True
    except (OSError, HTTPException, ValueError):
        return False
    finally:
        connection.close()


@click.command("flush-login-alerts")
@click.option("--limit", type=click.IntRange(min=1), default=20, show_default=True)
@click.option("--quiet-if-empty", is_flag=True, help="Skip the summary when no alerts are delivered.")
@with_appcontext
def flush_login_alerts(limit, quiet_if_empty):
    """Attempt safe delivery of pending login block notifications."""
    token = current_app.config["TELEGRAM_BOT_TOKEN"]
    chat_id = current_app.config["TELEGRAM_CHAT_ID"]
    if not token or not chat_id:
        click.echo("Telegram is not configured. Pending alerts were left in SQLite.")
        return

    connection = get_db()
    delivered = 0
    for _ in range(limit):
        alert, lease_until = _claim_alert(connection)
        if alert is None:
            break

        # Network I/O happens outside any SQLite write transaction.
        sent = _send_telegram(token, chat_id, alert)
        with connection:
            connection.execute(
                "UPDATE login_blocks SET telegram_pending = ?, telegram_lease_until = 0 "
                "WHERE id = ? AND telegram_lease_until = ?",
                (not sent, alert["id"], lease_until),
            )
        if not sent:
            current_app.logger.warning("login_alert_delivery_failed alert_id=%d", alert["id"])
            click.echo("Telegram delivery failed. The alert remains queued.")
            break
        delivered += 1

    if delivered or not quiet_if_empty:
        click.echo(f"Telegram alerts delivered: {delivered}")
