# Reference 3 — audit pass 1.1: deployment and ownership controls

Branch: `admin/dashboard-update-release`

## Additional verified findings

### Deployment account and deployment path
- `.github/workflows/admin-android-signed-release.yml` deploys the Worker with Wrangler using repository secret `CLOUDFLARE_API_TOKEN`.
- The workflow hardcodes Cloudflare account ID `cef651ec4e60b143acc3066a3ffdb7af` and deploys Worker name `snapdragon-cloud-platform-2026`.
- The workflow probes the public Worker update metadata and APK download after deployment.
- The repository does not prove who owns the Cloudflare account or who controls its billing, recovery email, account members, DNS zone, or API token. These must be verified in the Cloudflare account itself. Do not infer ownership from a project name or account ID.
- Admin APK signing credentials are supplied through GitHub Actions environment secrets (`ADMIN_KEYSTORE_BASE64`, password, alias, key password); no signing key material is embedded in the Gradle source. Ownership and recovery of the GitHub environment/repository secrets remain to be verified.

### D1 migration deployment concern
- `wrangler.toml` declares D1 migrations directory `migrations`.
- The signed-release workflow currently does not execute `wrangler d1 migrations apply`; it contains a comment saying migrations 0001–0004 were previously applied remotely.
- The current Worker health check requires tables introduced by later migrations, including client auth/session, notifications, releases, and ad config. A deployment can therefore publish new Worker code without proving that the remote D1 schema is current.
- Before the next production deploy, add a deliberate migration gate or a separate controlled migration workflow. Do not automatically apply migrations to production until the target account/database and backup/rollback plan are confirmed.

### Admin app enrollment/session contract
- Current Android enrollment client calls `/admin/enrollment/redeem`, `/admin/enrollment/challenge`, and `/admin/enrollment/complete`.
- Current Worker source handles `/api/admin/bootstrap-invite`, `/api/admin/bootstrap`, and `/api/admin/enroll`; those paths/protocols are not equivalent.
- Android session refresh currently calls `GET /api/admin/me` and reuses the same token; the inspected Worker does not provide refresh-token rotation. The current login response returns one access token, and Android copies it into the refresh-token field.
- This needs a single explicit security contract. Do not weaken device proof or invent a fake refresh token just to make the client appear connected.

## Next safe work item
Create a compatibility matrix for every Admin Android API method vs Worker route and response schema, then choose one coherent implementation:
- either implement the documented device-bound enrollment and refresh protocol in the Worker, or
- deliberately redesign the Android client around the currently implemented Worker protocol with an explicit security review.

No production secrets, account IDs, D1 data, or deployment settings were changed in this audit pass.
