# CampusSecure FFUF information disclosure lab

Use these resources only on the owned, isolated CampusSecure laboratory in
[LAB_GUIDE.md](../LAB_GUIDE.md). The existing `LAB_MODE` controls this
disclosure surface; the original three Burp authorization scenarios are
unchanged. No live scan or SSH login is claimed by this document.

The text fixtures live under `app/lab_fixtures/`, outside Flask's public
static directory. They contain fictional logs and configuration values.
The single exception is `backup/id_rsa`: a newly generated, disposable
RSA private key deliberately published for **this lab only**. Its public
half is [campussecure_lab_id_rsa.pub](campussecure_lab_id_rsa.pub). The
key does not grant SSH access unless an operator explicitly installs that
public half for a dedicated `campuslab` account on the isolated Ubuntu VM.
Never authorize this key on another machine or reuse it for another account.

| Resource | Vulnerable Mode | Secure Mode |
| --- | --- | --- |
| `/robots.txt` | 200, fictional internal path hints | 200, no internal path hints |
| `/sitemap.xml` | 200, benign fictional URL | 200, same content |
| `/backup/`, `/logs/`, `/old-config/`, `/server-info/` (also bare paths) | 200 | 404 |
| Eleven allowlisted files in those directories, including `/backup/id_rsa` | 200 | 404 |
| Unknown paths | 404 | 404 |

`robots.txt` is a crawler hint, not access control. Secure Mode enforces
the restriction in Flask even for an administrator. Both modes use the
same route map and SQLite schema. The bounded
[campussecure-routes.txt](campussecure-routes.txt) wordlist covers the
intended paths, a login baseline and one nonexistent control. Keep
enumeration limited to the authorized Host-only VM.

## Ubuntu values and dedicated account

The supplied VM screenshot shows `enp0s8` with `192.168.56.106/24`.
Confirm that this is the **Ubuntu Host-only adapter** before each demo;
the screenshot alone does not prove the hypervisor's network isolation:

```bash
ip -br -4 addr
ip -4 route
id campuslab
```

The Flask application never creates an OS account or inspects SSH. If
`campuslab` does not exist, the Ubuntu VM operator can create a fresh
non-privileged, password-disabled training account and install the
repository's public key. Run from the repository root on Ubuntu, only
after verifying Host-only isolation:

```bash
sudo adduser --disabled-password --gecos "" campuslab
sudo install -d -o campuslab -g campuslab -m 700 /home/campuslab/.ssh
sudo install -o campuslab -g campuslab -m 600 docs/ffuf/campussecure_lab_id_rsa.pub /home/campuslab/.ssh/authorized_keys
id campuslab
systemctl is-active ssh
```

Create the account only if absent; the `authorized_keys` command is for
this new dedicated account and would replace an existing file. Confirm
`campuslab` is not in the sudo group and has no unrelated privileges.
If the SSH service is not installed or running, configure it separately
on this isolated VM. Do not change host firewall rules to expose the VM
to a public, NAT, bridged or campus network.

## Start the vulnerable lab

The default fictional backup shows `ssh_lab_host=NOT_CONFIGURED`. To
include the verified Ubuntu IP and training username, set these values
on Ubuntu before starting `run.py` (replace the example IP if changed):

```bash
export CAMPUSSECURE_ENABLE_HOST_ONLY=1
export CAMPUSSECURE_HOST_ONLY_INTERFACE=enp0s8
export CAMPUSSECURE_HOST_ONLY_IP=192.168.56.106
export CAMPUSSECURE_LAB_SSH_USER=campuslab
LAB_MODE=vulnerable python run.py
```

`run.py` checks that the private IPv4 belongs to the named interface;
the operator still checks that the hypervisor adapter is Host-only. The
IP and username are captured at startup and inserted only into
`/backup/old-config.txt` in Vulnerable Mode. The fixture also identifies
`/backup/id_rsa`, port 22 and public-key authentication as **illustrative
lab configuration**; Flask does not test SSH connectivity.

## Planned manual comparison

After starting one mode at a time, a presenter may use the bounded
wordlist or browse `/backup/` and request `/backup/id_rsa` from Kali.
The expected HTTP result is `200` with the disposable lab key in
Vulnerable Mode and `404` in Secure Mode. If the Ubuntu training account
has been provisioned, save the returned key on Kali with mode `0600`
before a separately authorized SSH login. The private key is already
public in this repository; the web endpoint illustrates the application
exposure, not secrecy of the GitHub copy.

No password, personal key, production credential or real student data
belongs in this lab. Do not send such values in chat or screenshots.
Actual FFUF output, Host-only isolation, SSH login and LinPEAS findings
must be recorded as manual evidence only after they are performed.
