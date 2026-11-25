"""Issue one administrator invitation from a trusted operator shell.

Run from the server directory after migrations and runtime secrets are configured:
    SNAPDRAGON_ALLOW_INVITATION_ISSUANCE=1 python scripts/issue_admin_invitation.py

The raw invitation token is printed once after the database transaction commits.
Never paste it into source control, logs, tickets, or public chat.
"""
from __future__ import annotations

import os
import sys
from getpass import getpass

import psycopg

from app.security.admin_invitations import create_enrollment_invitation
from app.security.audit_repository import record_admin_audit_event


def main() -> int:
    if os.getenv("SNAPDRAGON_ALLOW_INVITATION_ISSUANCE") != "1":
        print("Refusing: set SNAPDRAGON_ALLOW_INVITATION_ISSUANCE=1 in the trusted operator environment.", file=sys.stderr)
        return 2

    environment = os.getenv("SNAPDRAGON_ENV", "development").strip().lower()
    if environment not in {"staging", "production"}:
        print("Refusing: invitation issuance is allowed only in staging or production.", file=sys.stderr)
        return 2

    dsn = os.getenv("SNAPDRAGON_DATABASE_URL")
    if not dsn:
        print("Refusing: SNAPDRAGON_DATABASE_URL is not configured.", file=sys.stderr)
        return 2

    email = input("Administrator email: ").strip()
    if not email:
        print("Refusing: email is required.", file=sys.stderr)
        return 2
    confirmation = getpass("Type ISSUE INVITATION to continue: ")
    if confirmation != "ISSUE INVITATION":
        print("Cancelled.")
        return 2

    try:
        with psycopg.connect(dsn) as connection:
            invitation, raw_token = create_enrollment_invitation(
                connection,
                email=email,
                created_by_admin_user_id=None,
                ttl_seconds=1800,
            )
            record_admin_audit_event(
                connection,
                actor_admin_user_id=None,
                action="admin.invitation.created",
                resource_type="admin_enrollment_invitation",
                resource_id=str(invitation.id),
                outcome="success",
                details={
                    "expires_at": invitation.expires_at.isoformat(),
                    "issuer": "trusted_operator_bootstrap",
                },
            )
            connection.commit()
    except Exception as exc:
        print(f"Invitation issuance failed ({type(exc).__name__}). No token was delivered.", file=sys.stderr)
        return 1

    print("\nONE-TIME INVITATION TOKEN (shown once):")
    print(raw_token)
    print(f"Expires at: {invitation.expires_at.isoformat()}")
    print("Deliver this token privately to the invited administrator.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
