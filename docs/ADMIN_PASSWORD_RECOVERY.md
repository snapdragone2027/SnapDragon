# SnapDragon Admin password recovery

Password recovery is available inside the Android Admin app and sends one-time codes through Resend.

## Resend setup

1. Create or sign in to a Resend account: https://resend.com/
2. Verify a sending domain in Resend and publish the DNS records it provides. The free plan currently includes up to 3 verified domains, 3,000 transactional emails per month, and 100 per day.
3. Create a Resend API key with permission to send email.
4. In the Cloudflare Worker settings for `snapdragon-cloud-platform-2026`, add:
   - Secret `RESEND_API_KEY`: the Resend API key (never commit it to GitHub).
   - Variable `RESEND_FROM`: a sender address on the verified domain, for example `SnapDragon Admin <security@your-verified-domain.example>`.
5. Apply D1 migration `0002_admin_password_recovery.sql` before enabling the flow.

The Worker sends through the Resend REST API. Until both Worker settings are configured and the sender domain is verified in Resend, reset requests will not send an email. The API uses a generic response and does not expose whether an email is registered.

## Recovery controls

- A six-digit code expires after 10 minutes and is stored only as a keyed HMAC using the existing high-entropy Worker secret.
- Only one active code is kept per administrator; a new code is rate-limited to one request per minute.
- Five invalid code attempts consume the challenge.
- A successful reset stores a PBKDF2 password hash, revokes all active sessions for that admin, and writes an audit event.
- The old password and reset code are never returned by the API or written to logs.
