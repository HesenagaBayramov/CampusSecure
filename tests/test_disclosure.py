"""Mode comparison and regression checks for fictional HTTP fixtures."""

from pathlib import Path
from xml.etree import ElementTree

import pytest

from app import create_app
from app.db import get_db, seed_db
from app.disclosure import FIXTURE_ROOT, LAB_FILES

ROOT = Path(__file__).resolve().parents[1]
FILE_PATHS = [
    f"/{directory}/{name}" for directory, names in LAB_FILES.items()
    for name in names
]
INTERNAL_PATHS = [
    *(f"/{directory}{suffix}" for directory in LAB_FILES for suffix in ("", "/")),
    *FILE_PATHS,
]


def make_app(tmp_path, mode):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-disclosure-key",
        "DATABASE": str(tmp_path / f"{mode}.sqlite3"),
        "LAB_MODE": mode,
    })
    with app.app_context():
        seed_db()
    return app


@pytest.mark.parametrize("mode", ["secure", "vulnerable"])
def test_internal_fixture_paths(tmp_path, mode):
    client = make_app(tmp_path, mode).test_client()
    expected = 200 if mode == "vulnerable" else 404
    for path in INTERNAL_PATHS:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == expected, path
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert client.head(path).status_code == expected
        if mode == "secure":
            assert b"LAB-SYNTHETIC" not in response.data
        elif path in FILE_PATHS:
            assert response.mimetype == "text/plain"
            assert b"LAB-SYNTHETIC" in response.data
        else:
            directory = path.strip("/")
            for filename in LAB_FILES[directory]:
                assert f"/{directory}/{filename}".encode() in response.data


@pytest.mark.parametrize("mode", ["secure", "vulnerable"])
def test_crawler_files(tmp_path, mode):
    client = make_app(tmp_path, mode).test_client()
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert robots.mimetype == "text/plain"
    for directory in LAB_FILES:
        assert (f"Disallow: /{directory}/".encode() in robots.data) == (mode == "vulnerable")
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert ElementTree.fromstring(sitemap.data).tag.endswith("urlset")
    assert b"campus-demo.example.test/login" in sitemap.data
    for directory in LAB_FILES:
        assert f"/{directory}/".encode() not in sitemap.data


@pytest.mark.parametrize("mode", ["secure", "vulnerable"])
def test_unknown_files_and_static_bypass(tmp_path, mode):
    client = make_app(tmp_path, mode).test_client()
    for path in (
        "/backup/unknown.txt", "/logs/unknown.log",
        "/backup/nested/unknown.txt", "/static/lab_fixtures/backup/old-config.txt",
        "/lab_fixtures/backup/old-config.txt", "/lab-not-present",
    ):
        assert client.get(path).status_code == 404, path


def test_secure_mode_even_for_admin(tmp_path):
    client = make_app(tmp_path, "secure").test_client()
    client.get("/login")
    with client.session_transaction() as session:
        token = session["csrf_token"]
    response = client.post("/login", data={
        "username": "admin", "password": "Admin123!", "csrf_token": token,
    })
    assert response.status_code == 302
    assert client.get("/admin/dashboard").status_code == 200
    assert all(client.get(path).status_code == 404 for path in INTERNAL_PATHS)


def test_startup_mode_is_immutable(tmp_path, monkeypatch):
    app = make_app(tmp_path, "secure")
    app.config["LAB_MODE"] = "vulnerable"
    monkeypatch.setenv("LAB_MODE", "vulnerable")
    assert app.test_client().get("/backup/").status_code == 404
    assert make_app(tmp_path, "vulnerable").test_client().get("/backup/").status_code == 200


@pytest.mark.parametrize("mode", ["secure", "vulnerable"])
def test_disclosure_does_not_change_database(tmp_path, mode):
    app = make_app(tmp_path, mode)

    def snapshot():
        with app.app_context():
            db = get_db()
            return [
                [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY 1")]
                for table in ("users", "student_profiles", "academic_requests", "announcements")
            ]

    before = snapshot()
    client = app.test_client()
    for path in ("/robots.txt", "/sitemap.xml", *INTERNAL_PATHS):
        client.get(path)
    assert snapshot() == before


def test_fixture_inventory_is_synthetic_and_outside_static():
    assert FIXTURE_ROOT == ROOT / "app" / "lab_fixtures"
    names = {p.relative_to(FIXTURE_ROOT).as_posix() for p in FIXTURE_ROOT.rglob("*") if p.is_file()}
    assert names == {p.lstrip("/") for p in FILE_PATHS} | {
        "robots-secure.txt", "robots-vulnerable.txt", "sitemap.xml",
    }
    for name in names:
        content = (FIXTURE_ROOT / name).read_text(encoding="utf-8")
        assert "LAB-SYNTHETIC" in content
        assert "PRIVATE KEY-----" not in content
        assert "Admin123!" not in content and "Student123!" not in content
        for line in content.splitlines():
            key, separator, value = line.partition("=")
            if separator:
                assert key.strip().lower() not in {
                    "password", "ssh_password", "private_key", "token",
                    "api_key", "secret_key",
                }
    assert "ssh_credential_reference=INSTRUCTOR_PROVISIONED_PUBLIC_KEY_ONLY" in (
        FIXTURE_ROOT / "backup" / "old-config.txt"
    ).read_text(encoding="utf-8")


def test_wordlist_matches_allowlisted_paths():
    entries = (ROOT / "docs" / "ffuf" / "campussecure-routes.txt").read_text().splitlines()
    assert len(entries) == len(set(entries))
    assert set(entries) == {p.lstrip("/") for p in INTERNAL_PATHS} | {
        "login", "robots.txt", "sitemap.xml", "lab-not-present",
    }


@pytest.mark.parametrize("mode", ["secure", "vulnerable"])
def test_operator_configured_lab_ssh_metadata(tmp_path, mode):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "DATABASE": str(tmp_path / "ssh-metadata.sqlite3"),
        "LAB_MODE": mode,
        "LAB_SSH_HOST": "192.168.56.10",
        "LAB_SSH_USER": "campuslab_student",
    })
    app.config["LAB_SSH_HOST"] = "192.168.56.99"
    app.config["LAB_SSH_USER"] = "campuslab_other"
    response = app.test_client().get("/backup/old-config.txt")
    if mode == "secure":
        assert response.status_code == 404
        assert b"192.168.56.10" not in response.data
        assert b"campuslab_student" not in response.data
        assert app.extensions["campussecure_lab_ssh"] is None
    else:
        assert response.status_code == 200
        assert response.mimetype == "text/plain"
        assert response.headers["Cache-Control"] == "no-store"
        assert b"ssh_lab_host=192.168.56.10" in response.data
        assert b"ssh_lab_user=campuslab_student" in response.data
        assert b"192.168.56.99" not in response.data
        assert b"campuslab_other" not in response.data
        assert b"ssh_credential_reference=INSTRUCTOR_PROVISIONED_PUBLIC_KEY_ONLY" in response.data


@pytest.mark.parametrize("host,user", [
    ("8.8.8.8", "campuslab"),
    ("127.0.0.1", "campuslab"),
    ("192.0.2.10", "campuslab"),
    ("192.168.56.10", "root"),
    ("192.168.56.10", "ubuntu"),
    ("192.168.56.10", "campuslab\npassword=example"),
    ("192.168.56.10", None),
    (None, "campuslab"),
])
def test_reject_unapproved_lab_ssh_metadata(tmp_path, host, user):
    with pytest.raises(ValueError, match="Lab SSH metadata|dedicated campuslab"):
        create_app({
            "TESTING": True,
            "DATABASE": str(tmp_path / "reject.sqlite3"),
            "LAB_MODE": "vulnerable",
            "LAB_SSH_HOST": host,
            "LAB_SSH_USER": user,
        })


def test_lab_ssh_metadata_defaults_to_fictional(tmp_path):
    response = make_app(tmp_path, "vulnerable").test_client().get("/backup/old-config.txt")
    assert response.status_code == 200
    assert b"ssh_lab_host=NOT_CONFIGURED" in response.data
    assert b"ssh_lab_user=campuslab" in response.data


def test_backup_demo_file_shows_only_synthetic_text(tmp_path, monkeypatch):
    secure = make_app(tmp_path, "secure").test_client()
    vulnerable = make_app(tmp_path, "vulnerable").test_client()
    assert secure.get("/backup/").status_code == 404
    assert secure.get("/backup/id_rsa").status_code == 404

    listing = vulnerable.get("/backup/")
    assert listing.status_code == 200
    assert b'<a href="/backup/id_rsa">id_rsa</a>' in listing.data

    demo_backup = tmp_path / "backup"
    demo_backup.mkdir()
    (demo_backup / "id_rsa").write_bytes(b"nonempty test fixture")
    monkeypatch.setattr("app.disclosure.FIXTURE_ROOT", tmp_path)

    response = vulnerable.get("/backup/id_rsa")
    assert response.status_code == 200
    assert b"SSH PRIVATE KEY PLACEHOLDER" in response.data
    assert b"NOT A REAL KEY" in response.data
    assert b"nonempty test fixture" not in response.data
    assert response.mimetype == "text/plain"
    assert "Content-Disposition" not in response.headers

    demo_file = tmp_path / "editable-demo-text"
    monkeypatch.setattr("app.disclosure.BACKUP_DEMO_FILE", demo_file, raising=False)
    demo_file.write_text(
        "SSH PRIVATE KEY PLACEHOLDER - NOT A REAL KEY\n"
        "Educational demonstration only.\n",
        encoding="utf-8",
    )
    edited = vulnerable.get("/backup/id_rsa")
    assert edited.status_code == 200
    assert edited.data.splitlines() == [
        b"-----BEGIN OPENSSH PRIVATE KEY-----",
        b"DEMO-ONLY!mZ4pQ8vT2nX7sK5wR9cL3gH6yF1dA0uB4eJ8kN2qV7zP5",
        b"DEMO-ONLY!tL9xC3rH6nW1gP8kS4vD2bJ7yM5aQ0eU9fZ3cR6wK2",
        b"DEMO-ONLY!hV5qN8zF2sM7pY3rG0xK6dW4bT9jL1cA8uE5nP2vS7",
        b"SSH PRIVATE KEY PLACEHOLDER - NOT A REAL KEY",
        b"Educational demonstration only.",
        b"-----END OPENSSH PRIVATE KEY-----",
    ]

    demo_file.write_text("unapproved file content", encoding="utf-8")
    rejected = vulnerable.get("/backup/id_rsa")
    assert rejected.status_code == 404
    assert b"unapproved file content" not in rejected.data
