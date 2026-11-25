"""TOTP primitives for administrator MFA.

The caller must encrypt the generated secret with an externally managed key before
persistence. Never log or return the secret outside the one-time enrollment flow.
"""
from datetime import datetime, timezone
from typing import Final

import pyotp

_ISSUER: Final = "SnapDragon"
_INTERVAL: Final = 30
_DIGITS: Final = 6
_MAX_WINDOW: Final = 1


def generate_totp_secret() -> str:
    """Generate a cryptographically random Base32 TOTP secret."""
    return pyotp.random_base32()


def build_totp_provisioning_uri(
    secret: str,
    account_name: str,
    *,
    issuer: str = _ISSUER,
) -> str:
    """Build the one-time authenticator enrollment URI.

    The returned URI contains the secret; treat it as a credential and never log it.
    """
    if not isinstance(account_name, str) or not account_name.strip():
        raise ValueError("account_name must be a non-empty string")
    if not isinstance(issuer, str) or not issuer.strip():
        raise ValueError("issuer must be a non-empty string")
    return pyotp.TOTP(secret, digits=_DIGITS, interval=_INTERVAL).provisioning_uri(
        name=account_name.strip(),
        issuer_name=issuer.strip(),
    )


def verify_totp_code(
    secret: str,
    code: str,
    *,
    now: datetime | None = None,
) -> int | None:
    """Return the matched 30-second counter, or None for an invalid/replayed candidate.

    The caller must atomically consume the returned counter in PostgreSQL using
    admin_mfa.last_accepted_totp_step before treating authentication as successful.
    Only the current time step and its immediate neighbors are accepted.
    """
    if not isinstance(code, str) or len(code) != _DIGITS or not code.isascii() or not code.isdigit():
        return None

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    totp = pyotp.TOTP(secret, digits=_DIGITS, interval=_INTERVAL)
    current_step = int(current_time.timestamp()) // _INTERVAL
    for step in range(current_step - _MAX_WINDOW, current_step + _MAX_WINDOW + 1):
        if step < 0:
            continue
        step_time = datetime.fromtimestamp(step * _INTERVAL, tz=timezone.utc)
        if totp.verify(code, for_time=step_time, valid_window=0):
            return step
    return None
