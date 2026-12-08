# Enumeration fixture inventory — Stage 1

Use these resources only on the owned, isolated CampusSecure laboratory
described in [LAB_GUIDE.md](../LAB_GUIDE.md). This is an extension of the
existing LAB_MODE configuration, not an additional application or mode.

The synthetic files reside in app/lab_fixtures, outside app/static.
The disclosure blueprint serves explicitly allowlisted files and directory
indexes. It never reads live host configuration, real logs, database rows
or credentials. The backup template may include explicitly approved lab
metadata at startup; the SSH credential reference is not a password or
authorization to connect to a system.

| Resource | Expected Vulnerable Mode | Expected Secure Mode |
| --- | --- | --- |
| /robots.txt | 200, fictional internal path hints | 200, no internal path hints |
| /sitemap.xml | 200, benign fictional public URL | 200, same content |
| /backup/, /logs/, /old-config/, /server-info/ (including bare paths) | 200 | 404 |
| Ten allowlisted files within those directories | 200 | 404 |
| Unknown paths | 404 | 404 |

robots.txt is a crawler instruction file, not access control. Secure
Mode enforces the restriction in the backend, including for administrators.
The sitemap uses a reserved fictional hostname, not the actual lab address.
Both modes use the same URL map and SQLite schema. The original three Burp
API scenarios remain unchanged.

The bounded wordlist campussecure-routes.txt contains all intended
fixture paths, the login baseline and one nonexistent control. No broad
scanning is authorized. Use the existing verified Host-only setup.
Full FFUF workflow, SSH provisioning, Linux assessment and evidence
collection are later stages. No live scan or manual tool result is claimed.


## Optional Ubuntu lab endpoint metadata

The default backup is fictional and contains ssh_lab_host=NOT_CONFIGURED.
On your isolated Ubuntu VM only, after verifying the Host-only interface
and manually provisioning a dedicated non-privileged, key-only training
account, configure CAMPUSSECURE_LAB_SSH_USER before starting run.py.
Use campuslab or a campuslab- / campuslab_ prefixed training name with
a lowercase alphanumeric suffix (up to 20 characters). Do not use a
personal, administrator, service or production account.

Replace these example values with the assigned interface, private address,
and actual dedicated lab account name:

```bash
export CAMPUSSECURE_ENABLE_HOST_ONLY=1
export CAMPUSSECURE_HOST_ONLY_INTERFACE=enp0s8
export CAMPUSSECURE_HOST_ONLY_IP=192.168.56.10
export CAMPUSSECURE_LAB_SSH_USER=campuslab
LAB_MODE=vulnerable python run.py
```

The existing selected_host() checks the assigned interface IPv4; the
operator must still verify VirtualBox Host-only isolation and account
permissions. The optional metadata additionally requires an RFC1918 IPv4.
The selected address and approved username appear only in
/backup/old-config.txt in Vulnerable Mode. Values are captured at
startup, not discovered from SSH or the OS. No password, private key,
SSH service state, account creation or security setting change is involved.
Secure Mode ignores the metadata and returns 404 for the backup.
Unset CAMPUSSECURE_LAB_SSH_USER for the default fictional fixture.
No deployment or SSH login is claimed by this change.
