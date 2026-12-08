"""Mode-gated HTTP exposure of synthetic teaching fixtures."""

from pathlib import Path

from flask import Blueprint, abort, render_template, send_from_directory

from . import lab_policy

bp = Blueprint("disclosure", __name__)
# Never place these fixtures in Flask's public static directory.
FIXTURE_ROOT = Path(__file__).with_name("lab_fixtures")
LAB_FILES = {
    "backup": ("old-config.txt", "backup-notes.txt", "database-info.txt"),
    "logs": ("application.log", "access.log", "error.log"),
    "old-config": ("server-settings.txt", "deployment-notes.txt"),
    "server-info": ("system-info.txt", "service-info.txt"),
}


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


def lab_file(directory, filename):
    require_disclosure_mode()
    if filename not in LAB_FILES[directory]:
        abort(404)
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
