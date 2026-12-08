# Enumeration fixture inventory — Stage 1

Use these resources only on the owned, isolated CampusSecure laboratory
described in [LAB_GUIDE.md](../LAB_GUIDE.md). This is an extension of the
existing LAB_MODE configuration, not an additional application or mode.

The synthetic files reside in app/lab_fixtures, outside app/static.
The disclosure blueprint serves explicitly allowlisted files and directory
indexes. It never reads live host configuration, real logs, environment
variables, database rows or credentials. The fictional SSH account
reference is not a password or authorization to connect to a system.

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
