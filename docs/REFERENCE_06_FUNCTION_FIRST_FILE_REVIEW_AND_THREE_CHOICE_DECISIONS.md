# SnapDragon Project — Reference 06: Function-First File Review and Three-Choice Decisions

Date: 2026-11-26
Repository: `xo6000/SnapDragon`
Working branch: `admin/dashboard-update-release`

## Purpose

This is the user's Reference 06. It supplements Reference 05 and governs the current file-by-file review workflow. Every file or resource must be explained by its actual purpose before the user is asked to choose what should happen to it.

## Required presentation for every item

For each inspected file, class, resource, endpoint, or proposed new file:

1. Show its item number, exact name, and exact repository path when known. Provide a direct GitHub link when the file exists in the repository and the URL is verified.
2. Explain in clear, practical language what the item currently does, where/how it is used, and why it matters to the SnapDragon plan. If it is a proposed new file that does not exist yet, say explicitly that it does not exist and describe its intended role; never describe an intended role as existing behavior.
3. State relevant dependencies, protected functionality, and likely consequences of changing or deleting it.
4. Present three separate choices directly beneath that exact item:
   - **Leave unchanged / سيبه زي ما هو:** do not edit, replace, move, or delete this item; preserve it as it is.
   - **Delete / احذفه:** propose deleting the target. Before execution, identify the exact containing folder, list its contents, explain what else would be removed and the consequences, then obtain a separate final confirmation. Do not infer that the user means deleting the whole repository or workspace.
   - **Modify / عدّله:** configure or replace the relevant contents/data so the item serves the user's own SnapDragon platform and data, while preserving the intended path and necessary behavior. Explain the exact proposed changes and dependencies first. Do not blindly replace vendor, media-provider, developer, advertising, monetization, or other protected services with SnapDragon endpoints.
5. Do not preselect a choice, infer a decision, or bundle one item's choice with another item's choice.

## Interactive selection requirements

- When practical, use visible, working per-item radio controls with all three choices and one clear submit action for the batch.
- Do not show a batch as only a list of unexplained filenames and choices.
- If interactive controls are unavailable or fail, accept the user's plain-text decisions without asking them to repeat working selections.
- Keep each item's selection attached to its exact item number and name.

## Review and execution sequence

1. Inspect files read-only and present them in manageable numbered batches, each with the function-first explanation and three choices.
2. Record the user's decisions for all batches. A selection records the user's intended disposition for review; it is not permission to execute a modification or deletion.
3. After all planned batches are reviewed, consolidate the selections into one complete review: list all unchanged items, all proposed modifications with exact SnapDragon-specific data/configuration changes, and every proposed deletion with the exact folder, its contents, and consequences.
4. Resolve dependencies and conflicts across the complete plan. Preserve all unchanged items exactly.
5. Ask for the user's final explicit approval of the consolidated execution plan. Until that approval, do not edit, delete, create, replace, deploy, publish, sign, migrate, or otherwise execute changes.
6. Even after the consolidated approval, respect Reference 05's separate approval boundaries for production deployment, database migrations, secrets, APK signing/publication, releases, merges to main, and operational data.
7. Execute only the approved plan, verify each change, and report exact paths, results, and limitations.

## Protected boundaries

- Keep the original APK and original DEX immutable.
- Preserve existing vendor/media extraction, YouTube/Google login, provider integrations, developer services, advertising, monetization, and existing app behavior unless a specific item-level change is described and explicitly approved.
- SnapDragon account/authentication and platform-specific features should be additive and separate from existing provider accounts unless the user approves a precisely described alternative.
- A static string or audit match is not proof that a service is actively used at runtime.
- Never claim that a file was modified, a folder deleted, a build completed, an APK installed, a runtime test passed, or a deployment succeeded unless it was actually performed and verified.

## Relationship to Reference 05

Reference 06 supplements Reference 05. If there is any conflict, follow the stricter approval boundary: explain first, record item-level choices, consolidate the complete plan, and obtain explicit final approval before execution.
