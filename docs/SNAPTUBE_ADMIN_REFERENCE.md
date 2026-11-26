# SnapDragon Admin — SnapTube Feature & Command Reference

**Status:** Working reference; not a claim that every listed feature is already implemented.
**Repository:** `xo6000/SnapDragon`
**Reference branch:** `admin/dashboard-update-release`
**Created:** 2026-11-26

## 1. Product decision (binding)

- Build a dedicated **SnapDragon Admin Android app**. After successful login, it must open the in-app administration dashboard, not a blank screen or a separate web registration page.
- Rebuild the useful capabilities we identify in the SnapTube control panel as SnapDragon-owned functionality. Do not reuse the old SnapTube admin account, credentials, private server, database, or private endpoints.
- SnapDragon Admin is a separate administrative plane. It must not connect directly to the customer app's primary database or alter that database. It may call only explicitly documented SnapDragon administration APIs. A failure or outage of Admin must not take down or block the customer app's core service.
- Two separate administrator accounts have the same full administrator role and permissions. Each action is attributed to the account that performed it; either account can be independently disabled and have its sessions revoked.
- Keep the workflow GitHub-first. Do not commit credentials, signing keys, tokens, or secrets.
- Do not ship a control as operational until its server endpoint, authorization, audit event, and tests exist.

## 2. What the repository actually contains about the original SnapTube APK

The existing `docs/APK_DISCOVERY.md` records an initial static scan of the supplied APK:
- 3,519 ZIP entries and six DEX files.
- Legacy SnapTube branding/service references.
- URL strings including `api.thejeu.com`, `img-app.thejeu.com`, `staging.api.snaptube.app`, Firebase references associated with `snaptube-eb104`, Google/YouTube and advertising-provider domains.
- Assets named `assets/ads_guide.json` and `assets/full_sites.json`.

**Important evidence boundary:** this scan does not contain the SnapTube administrator panel source, its screen captures, its menu catalogue, or a verified request trace. A URL/string in an APK does not prove that a panel command calls it or that a service is live. Therefore, this reference does not invent a SnapTube button-to-endpoint map. The original panel's exact feature list and command destinations remain an explicit reverse-engineering task: inspect the supplied APK/assets and any separately available panel export, then record each visible command, its request/route, payload, permission, and result with evidence.

## 3. Existing SnapDragon Admin UI found in the repository

Source inspected on `admin/dashboard-update-release`:
- `admin-android/app/src/main/java/com/snapdragon/admin/MainActivity.kt`
- `cloudflare/platform/dashboard/app.js`
- `cloudflare/platform/dashboard/index.html`
- `docs/ADMIN_API_CONTRACT.md`
- `docs/INDEPENDENT_PLATFORM_PLAN.md`

### Native Android app — verified current controls

| Screen/control | Current behavior |
|---|---|
| Login | Email + password; calls the native admin login API. |
| Session restore | Reads the encrypted refresh credential and attempts session refresh. |
| Admin session | Shows the signed-in state and session ID. |
| Load audit / Load more | Reads paginated admin audit events and displays action, resource, outcome, timestamp. |
| Logout | Revokes the current session and clears the local refresh credential. |

The inspected native screen currently has **login, session restore, audit history, and logout only**. It does not yet contain the complete SnapTube-style management dashboard.

### Existing web-dashboard JavaScript — routes and actions found

This is source code in the repository, not proof that every control is currently reachable from the shipped Android app. The current `index.html` is an app-only landing page and does not load this JavaScript as a web dashboard.

| UI action / function | HTTP destination | Purpose |
|---|---|---|
| Check platform status | `GET /health` | Display platform health. |
| Restore/check admin session | `GET /api/admin/me` | Validate current admin session. |
| Login | `POST /api/admin/login` | Authenticate email/password. |
| Logout | `POST /api/admin/logout` | End the current session. |
| Load services | `GET /api/admin/services` | List registered services. |
| Add service | `POST /api/admin/services` | Register name, kind, repository, branch, and public URL. |
| Load audit history | `GET /api/admin/audit?limit=25` | Read activity; pagination uses `before_time` and `before_id`. |
| Create first-admin invitation | `POST /api/admin/bootstrap-invite` | One-time bootstrap protected by the bootstrap header/secret. |
| Complete first-admin enrollment | `POST /api/admin/enroll` | Redeem invitation and create the initial administrator. |

### Documented native admin API contract

The checked-in `docs/ADMIN_API_CONTRACT.md` also documents:
- `POST /admin/enrollment/redeem`, `/admin/enrollment/challenge`, `/admin/enrollment/complete`
- `POST /admin/auth/challenge`, `/admin/auth/login`, `/admin/auth/refresh/challenge`, `/admin/auth/refresh`, `/admin/auth/logout`
- `GET /admin/me`, `GET /admin/audit`

These are the separate native bearer-session/MFA contract. Do not mix these paths with the older cookie-based `/api/admin/*` web contract without an explicit compatibility layer.

## 4. SnapDragon dashboard capability inventory to implement

These are target SnapDragon features to compare against the original panel; they are **not all confirmed SnapTube features** and are **not all implemented yet**.

1. **Overview:** platform/service health, key operational counters, recent events, warnings.
2. **Application & releases:** app identity, current version, release history, minimum supported version, update metadata.
3. **Services & deployments:** registered services, service kind, repository/branch/public URL, health and deployment state.
4. **Remote app configuration:** versioned settings and feature flags consumed by the SnapDragon client.
5. **Notifications:** device registration and notification campaign management, with delivery outcomes.
6. **Advertising configuration:** placements and ad settings, only where confirmed as a real product requirement.
7. **Downloads/content telemetry:** only metrics actually collected by the SnapDragon client and backend; do not fabricate data.
8. **Users/devices/support:** only after defining the data model, privacy boundary, authorized actions, and audit trail.
9. **Audit & security:** searchable activity, actor, action, target, timestamp, result, session/device management.
10. **Administrator management:** two equal full-admin accounts, independent sessions/MFA, revoke/disable and recovery flows.

## 5. Command-to-route mapping rule

For every SnapTube command we later verify, add a row with:
- Exact visible label and screen location.
- What the command changes or reads.
- Original request destination and method, if observed and authorized.
- Request fields and response fields (redacted of secrets and personal data).
- New SnapDragon API route.
- Required permission and confirmation/re-authentication rule.
- Audit event name and success/failure behavior.
- Automated test proving the action.

Never infer a route from a domain string alone. Never point SnapDragon at old SnapTube private services.

## 6. Implementation order

1. Complete evidence-based APK/panel inventory and command map.
2. Design the SnapDragon-owned API/data model for each confirmed capability.
3. Implement server authorization, validation, audit, and tests before exposing each control.
4. Add the post-login native dashboard and navigation to the SnapDragon Admin APK.
5. Integrate the two equal administrator accounts and independent session/MFA controls.
6. Verify Admin isolation: no direct customer-database access and no failure coupling to the core app.
7. Build/sign a new Admin update using the existing protected release workflow; do not change the customer APK or signing identity.

## 7. Explicit non-goals

- No SnapTube account takeover, credential reuse, private API access, or private database access.
- No direct Admin-to-customer-database connection.
- No claim that the candidate capability list is a recovered SnapTube feature list.
- No false “implemented” status for UI controls whose backend is absent.


## 8. Confirmed user requirement — parity, not a simplified redesign

The product requirement is **SnapTube-like parity, independently implemented for SnapDragon**. This supersedes any interpretation that a merely inspired, reduced, or intentionally simplified dashboard is acceptable.

- Target the same overall panel structure, screen/section coverage, navigation model, operational workflows, and command-level capabilities as the original SnapTube admin panel, to the extent each item can be verified from lawfully available materials.
- Recreate the user-facing experience and equivalent behavior in SnapDragon's own code and infrastructure; do not copy or depend on the other developer's private implementation, credentials, servers, databases, keys, or endpoints.
- Every recovered SnapTube feature must be translated into a SnapDragon-owned API/action with its own data model, authorization, audit attribution, validation, and tests.
- Preserve the independent-platform constraints in Section 1: dedicated SnapDragon Admin app, in-app login/dashboard, isolated control plane, no direct customer-database access, and two equal full-admin accounts.
- Do not reduce the target feature set simply because the current SnapDragon Admin foundation is smaller. Mark each item as **verified**, **implemented**, **blocked by missing evidence**, or **not yet implemented** so progress is transparent.
- Exact one-to-one parity cannot be claimed until the original panel's screens, menus, and command behavior have been inspected. If the repository lacks those materials, record the gap and continue inspecting the available APK/assets and any user-provided authorized reference material rather than inventing features or routes.

**Binding acceptance statement:** SnapDragon should provide the same practical administration experience and feature coverage as the SnapTube panel, but operate entirely as our own independent SnapDragon platform.
