# SnapDragon Project — Reference 05: User Approval and One-Step Change Control

Date: 2026-11-26
Repository: `xo6000/SnapDragon`
Working branch: `admin/dashboard-update-release`

## Purpose

This is the user's Reference 05. It establishes the review and approval workflow for all subsequent SDK inspection and modification work.

## Current working baseline

- The editable SDK is derived from the original SnapTube Premium APK.
- The immutable original APK and original DEX snapshot must remain preserved.
- The latest prepared editable workspace is `snapdragon-editable-dex-workspace-brand-integrated.zip`.
- SnapDragon branding resources have been added in an isolated overlay. The workspace integration pass includes a dedicated SnapDragon launcher icon reference and brand resources.
- The package/application identity remains `com.snaptube.premium`.
- The current result is a modified editable workspace, not a rebuilt, signed, installed, or runtime-tested APK.

## User-protected areas

Do not change these without a separate explicit approval:
- Layout XML
- Existing Drawables
- Existing Strings XML
- Preferences XML
- Navigation XML
- Native Libraries
- Existing Assets
- Existing download tools and media extraction/analysis
- YouTube/Google login and YouTube subscription behavior
- Existing advertising/monetization integrations
- Existing package ID and signing identity

New additive SnapDragon-specific resources may be created only within the approved branding scope. Do not overwrite existing files merely to apply branding.

## Required approval workflow for every future change

1. Stop before changing code, resources, configuration, server settings, or release files.
2. Present exactly one proposed change at a time in the following ordered format:
   - Reference/step number and proposed change name.
   - Exact files, classes, methods, endpoints, or resources affected.
   - What each affected item does today.
   - What the proposed change will do.
   - What will remain untouched.
   - Risks and how the change will be verified.
3. Ask the user to choose:
   - **Approve / نفّذ**
   - **Reject / لا تنفّذ**
4. Do not perform the proposed modification until the user explicitly approves it.
5. If rejected, record the rejection and move to the next proposal only when appropriate.
6. After approval, make only the approved change, verify it, and report exact results and limitations.
7. Never combine several unrelated modifications into one approval request.
8. Do not claim a build, runtime test, deployment, or successful integration unless it actually occurred and its result is verified.

## Additional mandatory rule: three choices for every inspected file

Whenever a report lists an inspected file, class, method, resource, endpoint, or other actionable item, show its exact path/name and a direct repository link where available, state its current function, and provide these three choices separately for that item:

1. **Keep unchanged / سيبه زي ما هو** — preserve the item exactly; do not edit or delete it.
2. **Delete / احذفه** — propose deletion of this exact item. Deletion is never automatic and requires the user's explicit selection and confirmation before execution.
3. **Modify / عدّله** — describe the exact proposed modification, its reason, affected dependencies, risks, and verification plan. Do not modify until the user explicitly approves the described change.

Rules for presenting these choices:
- The three choices must appear beside or immediately below each listed item, not only once for the entire report.
- Do not preselect a choice or infer the user's decision.
- If the user chooses Modify, present the exact change proposal and wait for approval before editing.
- If the user chooses Delete, confirm the exact target and consequences before deletion.
- A choice applies only to the exact item it is attached to; it does not authorize changes to related files or other items.
- Read-only inspection is not permission to edit, delete, or replace anything.
- For DEX and Smali audits, all findings remain read-only until the user separately approves a specific change.

## Next proposed work (not yet approved for modification)

A read-only DEX/Smali audit to identify the precise code paths for SnapDragon-owned branding/account/control functions and distinguish them from protected vendor features. The audit itself must not modify DEX or Smali. Any later code change discovered by the audit must be proposed separately for approval, with the three choices above shown for each relevant file/class.

## Explicit deployment boundary

No production Cloudflare deployment, database migration, secrets change, APK signing/publication, release, merge to `main`, or modification of operational user data without separate explicit approval.
