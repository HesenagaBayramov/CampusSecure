"""Mode-dependent API authorization and fictional disclosure decisions.

The API uses the original three authorization policies. The disclosure
blueprint uses a separate fixture-access policy. The normal HTML portal
keeps its existing ownership and role checks in either mode.
"""

from flask import current_app


def mode():
    # Captured when the app starts; changing an environment variable later
    # cannot switch the behavior of a running instance.
    return current_app.extensions["campussecure_lab_mode"]


def may_read_student_request(student_id, owner_id):
    return student_id == owner_id or mode() == "vulnerable"


def may_create_announcement(role):
    return role == "admin" or (mode() == "vulnerable" and role == "student")


def may_assign_own_role():
    return mode() == "vulnerable"


def may_disclose_lab_files():
    """Allow only the fictional fixture surface in Vulnerable Mode."""
    return mode() == "vulnerable"
