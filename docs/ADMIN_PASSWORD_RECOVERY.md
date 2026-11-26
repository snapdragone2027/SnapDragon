# SnapDragon Admin password recovery

Password recovery is available inside the Android Admin app.

## Cloudflare prerequisites

1. Add a sending domain under **Cloudflare Dashboard → Email Service → Email Sending**. Cloudflare Email Sending requires a domain using Cloudflare DNS and a verified sender domain.
2. Add the sender address as a Worker variable named `EMAIL_FROM`, for example `security@your-verified-domain.example`. Replace the example with an address on the domain you onboarded; do not use the example literally.
3. Deploy the Worker with the `EMAIL` send binding configured in `wrangler.toml`.
4. Apply D1 migration `0002_admin_password_recovery.sql`.

Until the sending binding and `EMAIL_FROM` are configured, the API returns HTTP 503 for reset requests and does not claim that an email was sent.

## Recovery controls

- The request endpoint always gives the same success response for registered and unregistered email addresses.
- A six-digit code expires after 10 minutes and is stored only as a keyed HMAC using the existing high-entropy Worker secret.
- Only one active code is kept per administrator; a new code is rate-limited to one request per minute.
- Five invalid code attempts consume the challenge.
- A successful reset stores a PBKDF2 password hash, revokes all active sessions for that admin, and writes an audit event.
- The old password and reset code are never returned by the API or written to logs.
