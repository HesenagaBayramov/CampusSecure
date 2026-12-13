"""Mode-gated HTTP exposure of synthetic teaching fixtures."""

from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
import re

from flask import Blueprint, Response, abort, current_app, render_template, send_from_directory

from . import lab_policy

bp = Blueprint("disclosure", __name__)
# Never place these fixtures in Flask's public static directory.
FIXTURE_ROOT = Path(__file__).with_name("lab_fixtures")
BACKUP_DEMO_FILE = Path(__file__).parent / "templates" / "disclosure" / "id_rsa"
BACKUP_DEMO_HEADER = b"SSH PRIVATE KEY PLACEHOLDER - NOT A REAL KEY"
BACKUP_DEMO_NOTES = {
    b"CampusSecure training lab: this file contains no usable credential.",
    b"Keep private keys outside directories served by the web application.",
    b"Educational demonstration only.",
}
LAB_FILES = {
    "backup": ("old-config.txt", "backup-notes.txt", "database-info.txt"),
    "logs": ("application.log", "access.log", "error.log"),
    "old-config": ("server-settings.txt", "deployment-notes.txt"),
    "server-info": ("system-info.txt", "service-info.txt"),
}


# Only RFC1918 addresses and dedicated training-account names are accepted.
# Never discover OS accounts, inspect live SSH settings or trust request headers.
PRIVATE_LAB_NETWORKS = tuple(
    IPv4Network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def configure_lab_ssh_metadata(app):
    """Capture optional operator-approved SSH lab metadata at startup."""
    app.extensions["campussecure_lab_ssh"] = None
    if app.extensions["campussecure_lab_mode"] != "vulnerable":
        return
    host = app.config.get("LAB_SSH_HOST")
    user = app.config.get("LAB_SSH_USER")
    if host is None and user is None:
        return
    if not isinstance(host, str):
        raise ValueError("Lab SSH metadata requires the verified Host-only IPv4")
    try:
        address = IPv4Address(host)
    except ValueError:
        raise ValueError("Lab SSH metadata requires a private IPv4") from None
    if not any(address in network for network in PRIVATE_LAB_NETWORKS):
        raise ValueError("Lab SSH metadata requires an RFC1918 IPv4")
    if not isinstance(user, str) or not re.fullmatch(r"campuslab(?:[-_][a-z0-9]{1,20})?", user):
        raise ValueError("Use a dedicated campuslab training account name")
    app.extensions["campussecure_lab_ssh"] = (str(address), user)


def require_disclosure_mode():
    if not lab_policy.may_disclose_lab_files():
        abort(404)


def fixture_response(directory, filename, mimetype="text/plain"):
    # Only fixed or allowlisted names reach this helper. No live host data.
    return send_from_directory(
        FIXTURE_ROOT / directory, filename, mimetype=mimetype,
        conditional=False, etag=False,
    )


@bp.after_request
def prevent_fixture_caching(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.pop("Last-Modified", None)
    return response


@bp.get("/robots.txt")
def robots():
    filename = (
        "robots-vulnerable.txt" if lab_policy.may_disclose_lab_files()
        else "robots-secure.txt"
    )
    return fixture_response("", filename)


@bp.get("/sitemap.xml")
def sitemap():
    return fixture_response("", "sitemap.xml", "application/xml")


def directory_index(directory):
    require_disclosure_mode()
    return render_template(
        "disclosure/directory.html", directory=directory,
        filenames=LAB_FILES[directory],
        file_endpoint=f"disclosure.{directory}_file",
    )


@bp.get("/backup/id_rsa")
def backup_demo_file():
    require_disclosure_mode()
    # The editable demo accepts only predefined lines. Never send arbitrary file bytes.
    try:
        with BACKUP_DEMO_FILE.open("rb") as demo_file:
            contents = demo_file.read(513)
    except OSError:
        abort(404)
    lines = contents.splitlines()
    if (
        len(contents) > 512
        or not lines
        or lines[0] != BACKUP_DEMO_HEADER
        or any(line not in BACKUP_DEMO_NOTES for line in lines[1:])
    ):
        abort(404)
    preview = b"\n".join((
        b"-----BEGIN OPENSSH PRIVATE KEY-----",
        b"DEMO-ONLY!mZ4pQ8vT2nX7sK5wR9cL3gH6yF1dA0uB4eJ8kN2qV7zP5",
        b"DEMO-ONLY!tL9xC3rH6nW1gP8kS4vD2bJ7yM5aQ0eU9fZ3cR6wK2",
        b"DEMO-ONLY!hV5qN8zF2sM7pY3rG0xK6dW4bT9jL1cA8uE5nP2vS7",
        *lines,
        b"-----END OPENSSH PRIVATE KEY-----",
    ))
    return Response(preview + b"\n", mimetype="text/plain")


def lab_file(directory, filename):
    require_disclosure_mode()
    if filename not in LAB_FILES[directory]:
        abort(404)
    metadata = current_app.extensions["campussecure_lab_ssh"]
    if directory == "backup" and filename == "old-config.txt" and metadata:
        # Only the fixed fictional template receives approved lab metadata.
        host, user = metadata
        content = (FIXTURE_ROOT / "backup" / "old-config.txt").read_text(encoding="utf-8")
        content = content.replace("ssh_lab_host=NOT_CONFIGURED", f"ssh_lab_host={host}")
        content = content.replace("ssh_lab_user=campuslab", f"ssh_lab_user={user}")
        return Response(content, mimetype="text/plain")
    return fixture_response(directory, filename)


# Explicit prefixes avoid shadowing existing portal routes. Both directory
# spellings use the same mode check instead of redirecting in Secure Mode.
for directory in LAB_FILES:
    bp.add_url_rule(
        f"/{directory}/", endpoint=f"{directory}_index",
        view_func=directory_index, defaults={"directory": directory},
        methods=["GET"], strict_slashes=False,
    )
    bp.add_url_rule(
        f"/{directory}/<filename>", endpoint=f"{directory}_file",
        view_func=lab_file, defaults={"directory": directory},
        methods=["GET"],
    )
