# Incident Response and Deployment Checklist

This runbook is a starting point. Assign real operators and contact channels before production.

## Before any public deployment

- [ ] Choose a managed host and region; keep origin services private.
- [ ] Put a managed CDN/WAF and DDoS-protected ingress in front of the origin.
- [ ] Configure provider-managed DDoS protection, OWASP managed rules, bot controls, request-size limits, and route-specific rate limits.
- [ ] Restrict origin ingress to the CDN/load-balancer network; verify spoofed forwarding headers are rejected.
- [ ] Place PostgreSQL and Redis on private networks; require TLS and least-privilege credentials.
- [ ] Store secrets in the host's secret manager; never in Git, APK resources, build logs, or client configuration.
- [ ] Configure encrypted off-host backups and complete a restore drill.
- [ ] Configure centralized, redacted logs and alerts for WAF events, login abuse, admin-device changes, privilege changes, and deployments.
- [ ] Complete admin MFA, session/device revocation, audit logging, and independent penetration testing.
- [ ] Confirm a rollback image and an operator-approved incident contact path.

## Suspected attack

1. Preserve timestamps and relevant WAF, application, identity, deployment, and database audit logs.
2. If administrator credentials or sessions may be exposed, revoke all active sessions and disable the affected account pending verification.
3. If a device may be compromised, revoke its device registration and require fresh enrollment.
4. If an application secret is exposed, rotate it in the secret manager and redeploy; do not merely delete it from the current source tree.
5. If the origin is under attack, apply provider-level WAF/rate-limit controls or temporarily restrict ingress. Do not rely on app code to absorb volumetric DDoS.
6. If data integrity is in doubt, isolate write paths, preserve evidence, and restore only from a verified clean backup.
7. Record actions, scope, impact, and follow-up remediation. Notify affected parties as legally required.

## Recovery

- Restore from a known-good image and verified backup.
- Rotate affected credentials and signing material using documented procedures.
- Re-enable admin access only after MFA, device trust, and audit visibility are confirmed.
- Run regression and security tests, then monitor elevated alerts after recovery.

This repository does not yet configure a real CDN/WAF, hosting account, database, or production alerting destination. Those controls must be provisioned and tested in the chosen provider account.
