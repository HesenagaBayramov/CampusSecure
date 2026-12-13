# CampusSecure — University Web Security Laboratory

CampusSecure is a fictional university student portal for an authorized, isolated Information Security laboratory. Students can sign in, view a dashboard, edit contact details, follow academic requests, and read announcements. Administrators can review requests and manage announcements. The same Flask application supports three controlled API authorization scenarios for manual comparison with Burp Suite.

**Academic purpose:** demonstrate how server-side ownership, role, and field authorization affect HTTP responses and database state. `LAB_MODE=secure` is the default. `LAB_MODE=vulnerable` changes the three documented API authorization decisions and enables the fictional HTTP disclosure surface for this synthetic lab. The interface, routes, and schema are the same in both modes. No real people, university systems, external APIs, cloud services, or public targets are involved.

## Technology and features

| Area | Implementation |
| --- | --- |
| Backend | Python 3, Flask application factory and blueprints |
| Data | SQLite with bound SQL parameters and repeatable fictional fixtures |
| Identity | Werkzeug password hashes, Flask signed cookie sessions, server-side role checks |
| Browser protection | Session CSRF token on POST forms and API POST requests |
| Frontend | Jinja2, HTML5, CSS3, Bootstrap 5.3.3 served locally, vanilla JavaScript |
| Verification | pytest and unittest with temporary SQLite databases |

The portal includes login/logout; student dashboard, profile, request list and detail pages; administrator dashboard, request approval/rejection, and announcement create/edit/delete; responsive navigation and error pages. The lab API offers request retrieval, announcement creation, and profile updates. Academic request IDs are stable: Alice owns **101 (pending)** and Bob owns **201 (approved)** after every reset.

## Repository layout

```text
CampusSecure/
├── app/
│   ├── __init__.py              # Flask factory, session loading, CSRF, errors
│   ├── auth.py                  # Login, logout, HTML role decorator
│   ├── student.py               # Student HTML routes
│   ├── admin.py                 # Administrator HTML routes
│   ├── api.py                   # Three JSON lab endpoints
│   ├── lab_policy.py            # Mode-specific authorization decisions
│   ├── db.py                    # SQLite schema, seed and reset functions
│   ├── templates/              # Base, login, student, admin and error pages
│   └── static/                 # Portal CSS/JS, SVG icons, local Bootstrap
├── scripts/
│   ├── seed_db.py
│   ├── reset_db.py
│   └── build_presentation.py
├── tests/
│   ├── test_app.py
│   ├── test_lab_modes.py
│   └── test_security.py
├── docs/
│   ├── LAB_GUIDE.md
│   ├── SECURITY_REPORT.md
│   ├── PROJECT_ARCHITECTURE.md
│   ├── PRESENTATION_OUTLINE.md
│   └── presentation/
│       ├── CampusSecure_Presentation.pptx
│       └── SPEAKER_NOTES.md
├── run.py
├── requirements.txt
├── requirements-dev.txt
├── requirements-presentation.txt
└── PROJECT_SPEC.md
```

SQLite data is created at `instance/campussecure.sqlite3` by default. The `instance/` directory, databases, and virtual environment are local artifacts excluded by `.gitignore`.

## Ubuntu Server 24.04 setup

Use a local checkout of this repository. Obtain Python packages and tools before disconnecting any temporary installation network. In the repository root:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip iproute2 curl
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.seed_db
```

`seed_db` creates the SQLite schema and inserts missing demo rows. It is idempotent and keeps existing edits. To restore all original roles, passwords, requests, statuses, profiles, and announcements, stop the server and run:

```bash
python -m scripts.reset_db
```

For testing tools, install the separate development requirements:

```bash
python -m pip install -r requirements-dev.txt
```

`requirements.txt` contains only Flask; `requirements-dev.txt` adds pytest. No runtime download is needed for the frontend assets.

### Fictional demo accounts

| Username | Password | Role |
| --- | --- | --- |
| `alice` | `Student123!` | Student |
| `bob` | `Student123!` | Student |
| `admin` | `Admin123!` | Administrator |

These published credentials are for the isolated lab only. Passwords are stored as Werkzeug hashes, never plaintext.

## Start a local instance

From an activated Ubuntu virtual environment, reset before a comparison and start **Secure Mode**:

```bash
python -m scripts.reset_db
LAB_MODE=secure python run.py
```

Open `http://127.0.0.1:5000/login` on the same machine. Omitting `LAB_MODE` also selects Secure Mode. Stop with `Ctrl+C` before changing modes. To start **Vulnerable Mode**:

```bash
python -m scripts.reset_db
LAB_MODE=vulnerable python run.py
```

Changing `LAB_MODE` requires an application restart; there is no website switch. Use a fresh login after a restart. `run.py` binds to `127.0.0.1:5000` by default, with Flask debug and the reloader disabled. An unsupported mode fails at startup.

### Explicit Host-only VM interface

For the authorized Ubuntu/Kali demonstration, place both VMs on the same **isolated Host-only** network. Verify the Ubuntu adapter's real name and private IPv4 address with `ip -br -4 addr`; replace the placeholders below with those values. Disconnect NAT and bridged adapters before running Vulnerable Mode, and confirm the lab has no public route. Leave host firewall protections enabled.

```bash
export CAMPUSSECURE_ENABLE_HOST_ONLY=1
export CAMPUSSECURE_HOST_ONLY_INTERFACE='<verified-interface-name>'
export CAMPUSSECURE_HOST_ONLY_IP='<verified-private-IPv4>'
python -m scripts.reset_db
LAB_MODE=secure python run.py
```

For Vulnerable Mode, stop the server, reset again, and run `LAB_MODE=vulnerable python run.py` with the same verified Host-only variables. Startup rejects incomplete settings, unspecified addresses such as `0.0.0.0`, and an address not assigned to the named interface. The program cannot prove a hypervisor adapter is Host-only; the operator must verify that network property. See [the lab guide](docs/LAB_GUIDE.md) for VM connectivity, Burp Proxy/Repeater setup, request examples, and shutdown.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `LAB_MODE` | `secure` | `secure` or `vulnerable`; read once at startup |
| `CAMPUSSECURE_DATABASE` | `instance/campussecure.sqlite3` | Alternate SQLite file; its parent directory must exist |
| `CAMPUSSECURE_SECRET_KEY` | Random key at startup | Stable private session key when sessions must survive a restart |
| `CAMPUSSECURE_ENABLE_HOST_ONLY` | Unset | Must be `1` for a non-loopback bind |
| `CAMPUSSECURE_HOST_ONLY_INTERFACE` | Unset | Explicit named local Host-only adapter |
| `CAMPUSSECURE_HOST_ONLY_IP` | Unset | Private IPv4 assigned to that adapter |

The development entry point is for this local lab, not deployment on a public interface. Do not use the published credentials or the HTTP session configuration for real data.

### Login rate limiting and optional Telegram alerts

CampusSecure counts failed sign-ins for each connection IP in a rolling window. The fifth failure within 60 seconds starts a 120-second block by default. During the block, POST `/login` returns [429 Too Many Requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/429) with `Retry-After` in seconds, even for correct credentials. The login page can still be opened. A login rejected by CSRF validation before a block does not count as a credential failure.

The IP comes from Flask's `request.remote_addr` in a direct Host-only deployment. Client-supplied `X-Forwarded-For` is ignored. SQLite keeps recent failures and each block's IP, failure count, and start and expiry times as Unix timestamps. Startup creates the security tables in existing databases without reseeding them.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `CAMPUSSECURE_LOGIN_MAX_FAILURES` | `5` | Failed sign-ins needed to start a block |
| `CAMPUSSECURE_LOGIN_WINDOW_SECONDS` | `60` | Rolling counting window in seconds |
| `CAMPUSSECURE_LOGIN_BLOCK_SECONDS` | `120` | Duration of a new block in seconds |
| `CAMPUSSECURE_TELEGRAM_BOT_TOKEN` | Unset | Bot API token |
| `CAMPUSSECURE_TELEGRAM_CHAT_ID` | Unset | Destination chat ID |

The numeric settings must be positive integers. Each new block logs one `login_block_started` event with the IP, failure count and duration. The login security code never logs the password, session cookie, CSRF token or Telegram credentials.

Set both Telegram variables before starting the app to queue one notification per new block. The message contains the IP, failure count and block duration. The login handler only writes to SQLite. From a process using the same database and with authorized Internet access, run `python -m flask --app app flush-login-alerts` to send up to 20 queued messages using the [Telegram Bot API](https://core.telegram.org/bots/api#sendmessage). For automatic delivery, enable the Ubuntu timer described below. In a Host-only environment without Internet, failed deliveries remain queued for the next run. After an ambiguous network timeout, Telegram may have accepted the message before the app can confirm delivery, so a retry can result in a duplicate message. The lab reset also clears rate-limit history and queued alerts.

**Local demo with Burp Suite.** In the isolated lab, use a demo student account and submit an incorrect password five times from the same browser/IP within 60 seconds. Observe the fifth login response in Burp HTTP history, including `429` and `Retry-After`. Show the `login_block_started` event in the Flask console. After the block expires, sign in with the correct demo credentials. If Telegram is configured and connectivity is permitted, run the delivery command and show the alert in the test chat. On a Host-only run, show that the alert remains queued locally.

#### Automatic Telegram alerts on Ubuntu

The optional [systemd user timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html) checks the queue roughly every 10 seconds. Flask keeps running while a separate service delivers alerts. Failed deliveries stay queued until a later timer run succeeds.

The supplied service uses `~/CampusSecure-login-demo` for the application, `~/CampusSecure/.venv/bin/python` for Flask, and `~/CampusSecure/instance/campussecure.sqlite3` as the shared database. If the server uses different paths, edit `WorkingDirectory`, `ExecStart` and `CAMPUSSECURE_DATABASE` in the installed unit as appropriate. Keep Flask and the timer on the same database.

From the updated demo checkout, enter the bot credentials into private files and enable the timer. Use a fresh bot token if the old one has been shared. systemd loads these files as [service credentials](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#LoadCredential=).

```bash
(
  umask 077
  install -d -m 700 "$HOME/.config/campussecure"
  read -rsp "Bot token: " bot_token </dev/tty
  printf '\n'
  read -rp "Chat ID: " chat_id </dev/tty
  if [ -z "$bot_token" ] || [ -z "$chat_id" ]; then
    echo "Both the bot token and Chat ID are required."
    exit 1
  fi
  printf '%s\n' "$bot_token" > "$HOME/.config/campussecure/telegram-token"
  printf '%s\n' "$chat_id" > "$HOME/.config/campussecure/telegram-chat-id"
  chmod 600 "$HOME/.config/campussecure/telegram-token" "$HOME/.config/campussecure/telegram-chat-id"
) &&
install -D -m 644 deploy/systemd/campussecure-telegram.service "$HOME/.config/systemd/user/campussecure-telegram.service" &&
install -D -m 644 deploy/systemd/campussecure-telegram.timer "$HOME/.config/systemd/user/campussecure-telegram.timer" &&
systemctl --user daemon-reload &&
systemctl --user enable --now campussecure-telegram.timer
```

For the Flask terminal, either export the current Telegram settings as above or reuse the credential files:

```bash
unset CAMPUSSECURE_TELEGRAM_BOT_TOKEN CAMPUSSECURE_TELEGRAM_CHAT_ID
export CREDENTIALS_DIRECTORY="$HOME/.config/campussecure"
export CAMPUSSECURE_DATABASE="$HOME/CampusSecure/instance/campussecure.sqlite3"
```

Start or restart Flask with the existing Secure Mode Host-only settings. After the fifth failed login, leave Flask running and use these commands to show the timer and delivery log:

```bash
systemctl --user list-timers campussecure-telegram.timer
journalctl --user -u campussecure-telegram.service -f
```

The timer runs while the user manager is active. To keep it running after logout and start it at boot, enable [user lingering](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html#enable-linger%20%5BUSER%E2%80%A6%5D) if appropriate with `loginctl enable-linger "$USER"`. To stop automatic delivery, use `systemctl --user disable --now campussecure-telegram.timer`.

## Controlled security comparison

Sign in through `/login`; API calls use the same session cookie. For API POST requests, send the **post-login** CSRF token in `X-CSRF-Token`, a JSON `csrf_token` field, or a form `csrf_token` field. Obtain it from a portal form after login because login rotates the session. Reset the database before each scenario.

| Scenario as Alice | Endpoint | Vulnerable Mode | Secure Mode |
| --- | --- | --- | --- |
| Read Bob's request | `GET /api/requests/201` | `200`, Bob's fictional record | `403` |
| Create an administrator announcement | `POST /api/admin/announcements` | `201`, row saved | `403`, no row saved |
| Submit `role=admin` in profile update | `POST /api/profile` | `200`, Alice's role saved as admin | `403`, role unchanged |

Normal authentication, CSRF checks, and ordinary HTML role/ownership checks remain active in both modes. The complete endpoint contracts are in [PROJECT_SPEC.md](PROJECT_SPEC.md). The [lab guide](docs/LAB_GUIDE.md) gives the manual procedure and expected database effects.

## Automated tests

After installing `requirements-dev.txt`, run all tests from the repository root:

```bash
python -m pytest -q
```

The original unittest suite can also be run separately:

```bash
python -m unittest discover -s tests -v
```

Both suites use temporary SQLite databases and do not mutate the default demonstration database. Stage 5 verification results and distinctions between automated and pending manual evidence are recorded in [the security report](docs/SECURITY_REPORT.md).

## Troubleshooting and safety

| Symptom | Check |
| --- | --- |
| `ModuleNotFoundError` | Activate `.venv`; install `requirements.txt` or `requirements-dev.txt` for tests. |
| `no such table: users` | From the repository root, run `python -m scripts.seed_db` or `python -m scripts.reset_db`. |
| Login redirects unexpectedly after restart | The default secret key changes on restart; sign in again. |
| API POST returns `400` | Use a fresh CSRF token from a page loaded after login and a valid JSON/form body. |
| API returns `401` | Sign in again; check the session cookie. |
| An expected mode result differs | Check the server's `LAB_MODE`, restart it, reset data, and use the correct demo account. |
| Host-only startup fails | Verify all three Host-only settings and the selected adapter's assigned private IPv4. |
| Kali cannot connect | Check the two VM adapters, IP routes, Flask listener, and existing firewall policy. Do not bind to `0.0.0.0` or disable the firewall. |

Use only the fictional seed data and an explicitly authorized, isolated target. Do not run broad automated scanners or connect the vulnerable instance to a public or university network. The bounded enumeration fixture inventory is documented below. Finish by stopping Flask, closing Burp, and resetting the database if the demo should return to its original state.

Additional documents: [architecture](docs/PROJECT_ARCHITECTURE.md), [security report](docs/SECURITY_REPORT.md), and [seven-slide presentation outline](docs/PRESENTATION_OUTLINE.md).

## Editable presentation

The PowerPoint deck is [CampusSecure_Presentation.pptx](docs/presentation/CampusSecure_Presentation.pptx). Its diagrams, labels, cards, and screenshot placeholders are editable PowerPoint shapes. To regenerate it from the repository root:

```bash
python -m pip install -r requirements-presentation.txt
python -m scripts.build_presentation
```

The build script reopens the saved PPTX and checks its seven-slide structure. Brief presenter notes are in [SPEAKER_NOTES.md](docs/presentation/SPEAKER_NOTES.md). Manual Burp captures remain placeholders until the authorized lab is performed.

## Information disclosure extension — Stage 1

The existing LAB_MODE controls four synthetic HTTP directories and their
allowlisted files. Vulnerable Mode serves them; Secure Mode returns 404.
Fixtures are outside app/static. No real logs, system data, passwords or
SSH keys are served. The original three Burp scenarios are unchanged.
See [fixture inventory and wordlist](docs/ffuf/README.md) for the expected
HTTP comparison. Tests are in tests/test_disclosure.py. The later FFUF,
SSH and Linux assessment procedures and real observations remain pending.

For optional operator-approved SSH endpoint metadata in the fictional backup,
see [the Host-only deployment example](docs/ffuf/README.md#optional-ubuntu-lab-endpoint-metadata).
No real credentials are stored in the project or served through HTTP.
