# Reference 2 — Revised Scope Directive (2026-11-26)

User instruction: leave the six feature groups below completely out of the current work and focus only on everything else.

## Explicitly excluded — do not investigate, replace, modify, or migrate in this workstream
1. Video metadata and quality retrieval.
2. Video search and video-list display.
3. App configuration and URL-rewrite rules.
4. Extractor-service availability checks.
5. YouTube signature deciphering.
6. Notifications, app updates, and bookmarks.

Do not spend further analysis time tracing their APIs, DTOs, payloads, or replacement services unless the user later reopens this scope.

## Active scope — focus on the remaining SnapTube-to-SnapDragon conversion work
1. App identity and branding: visible SnapTube names, labels, logos, icons, splash assets, package/application metadata where safely changeable.
2. Firebase and project-linked infrastructure: identify project IDs, initialization paths, Remote Config, Crashlytics, Performance, database references, and ownership. Do not access or reuse third-party credentials.
3. Advertising SDKs and mediation: InMobi, Pangle/ByteDance, and any other ad-related SDKs; map initialization, placements, consent/privacy behavior, and options to retain, replace, or disable.
4. Analytics and telemetry: SensorsData and other measurement SDKs; identify event collection, destinations, identifiers, and consent behavior.
5. Remaining Android identity/integration surface not tied to excluded features: package name, manifest metadata, providers/authorities, app links/deep links, permissions, exported components, and signing/update identity implications.
6. Remaining SnapTube-owned web links, support/contact/about/legal/social references and other branding/configuration strings not part of excluded functionality.
7. Any other third-party network integrations outside the six excluded groups; classify owner, purpose, privacy implications, and whether actively initialized.

## Execution rules
- Work only on branch `admin/dashboard-update-release`; never merge to `main` without explicit approval.
- Preserve original split APK parts and checksum; use derived copies only.
- Do not modify APK until the exact target and side effects are documented.
- Do not remove SDKs, permissions, endpoints, or components merely because their names look legacy.
- Do not embed secrets or reuse credentials/projects without authorization.
- Report static evidence separately from runtime-confirmed behavior.
- If APK binary limitations prevent a safe change, state that plainly; do not claim full conversion.
- Keep `customer-android` out of scope.
