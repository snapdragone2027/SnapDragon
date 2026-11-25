# SnapDragon Security Architecture

## Security objective

Assume the public API will be continuously probed from the internet. The goal is layered prevention, containment, detection, and recovery—not a promise that compromise is impossible.

## Trust boundaries

- The Android client is untrusted. APK possession, a package name, a static API key, a custom header, or a claimed device ID never grants administrative authority.
- SnapDragon Admin is a user interface, not the security boundary. Every privileged action must be authorized by the API.
- The API, database, identity provider, signing keys, deployment account, and edge/WAF are separate trust boundaries.
- A fully compromised application host can alter its own process and data. High-value signing keys and recovery credentials must therefore not live on that host.

## Administrative access (implemented scaffold; production rollout gate)

The repository now contains FastAPI administrator authentication routes in `server/app/admin_auth_routes.py`, backed by password verification, TOTP, registered-device challenge/signature proof, short-lived access credentials, rotating refresh credentials, and session revocation. These are implemented application components, not evidence that the API is deployed or safe to expose publicly. Keep production administrator access disabled until every deployment gate below is independently configured and verified. The Android APK is present only as split binary parts with an assembly/hash-check script; this repository snapshot does not include Android source code or a verified client implementation that signs server challenges using a protected Android Keystore key.

Before production rollout, implement and verify all of the following:

1. Exactly two individually identifiable administrator accounts, both with the same narrowly scoped role; no shared login.
2. Password hashing with Argon2id using a maintained library and calibrated parameters. Never store or log plaintext passwords.
3. Mandatory MFA (TOTP or phishing-resistant passkeys; prefer passkeys where practical), recovery codes stored hashed, and secure enrollment/recovery.
4. Short-lived access tokens and rotating, revocable refresh sessions. Store only hashed refresh-token identifiers; support per-device and global revocation.
5. Device enrollment bound to a per-install private key held by Android Keystore. Use proof-of-possession/challenge-response and replay protection. Do not treat device attestation as a sole authorization factor.
6. Server-side role and resource authorization on every request. No authorization decisions based on client-supplied role, account ID, package name, IP address, or UI visibility.
7. Step-up MFA for high-impact actions (changing admins, rotating keys, publishing updates, modifying security settings, destructive actions).
8. Immutable/append-only audit events for sign-ins, MFA, device enrollment/revocation, permission changes, and every administrative mutation. Never log secrets or full tokens.
9. Login and API abuse controls at the edge and application gateway: per-IP, per-account, per-device and global limits; progressive delays; credential-stuffing detection; bounded request sizes; bot challenges where appropriate. Use a shared store such as Redis or managed gateway counters across replicas. In-memory limits are not production protection.
10. Fail closed when identity, session, device proof, or authorization checks are unavailable. Health checks must not disclose internal configuration.

A copied or reverse-engineered APK must not be sufficient to impersonate an administrator. A static secret embedded in an APK is considered public.

## Internet edge and hostile traffic

- Put the service behind a managed CDN/WAF and DDoS-protected load balancer. Do not expose the origin directly to the public internet; allow origin traffic only from the edge where the hosting provider supports it.
- Enable managed OWASP rules, reputation/bot controls, request-size limits, connection/time limits, and per-route rate limits. Tune rules against legitimate mobile traffic and monitor false positives.
- Use TLS 1.2+ (prefer TLS 1.3), automated certificate renewal, and HSTS at the trusted HTTPS edge. Configure trusted proxy headers only for known proxy hops.
- Restrict outbound network access to required dependencies. Keep database/cache private, encrypted, and inaccessible from the public internet.
- Apply least-privilege service identities, separate production/staging, and short-lived deployment credentials. Protect GitHub Actions with minimal permissions, protected environments, and reviewed changes.

## Runtime hardening in this scaffold

- Admin authentication routes exist, but their presence does not make the backend production-deployed or production-approved.
- No authentication bypass is provided; privileged API handlers must continue to enforce server-side identity, session, device, and authorization checks.
- CORS is allow-list only; empty by default.
- Production startup requires explicit trusted hostnames.
- Security response headers are applied by the API. HSTS is emitted only on HTTPS requests; configure it at the edge too.
- No secrets are committed. Configuration is supplied through the deployment environment/secret manager.
- Application-level rate limiting is deliberately not faked with process-local counters. Configure shared gateway/Redis enforcement before public deployment.

## Detection and recovery

- Centralize redacted logs, security events, WAF events, and infrastructure audit logs. Alert on repeated failures, unusual geographies/volumes, new admin devices, privilege changes, and unexpected deployments.
- Keep encrypted, versioned, off-host backups; test restoration. Define incident contacts, key rotation, session revocation, and a documented isolation procedure.
- Maintain dependency scanning, secret scanning, code scanning, SBOMs, and signed/reproducible release practices.
- Perform independent penetration testing before launch and after major auth or infrastructure changes.

## Deployment gate

Do not expose this API publicly or create production administrator accounts until the edge/WAF, private origin, managed rate limiting, database access controls, MFA/session/device design, audit pipeline, backup restore test, monitoring, and incident runbook are implemented and verified. CI passing is not a security certification.
