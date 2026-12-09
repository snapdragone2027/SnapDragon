# SnapDragon - PROJECT STATE (read this first, every new chat)

SnapDragon is the owner's own app: a rebranded build of a Snaptube base APK.
It must NEVER go back to Snaptube branding, hosts, or routes.

## Architecture (3 parts, deliberately decoupled)
1. Android APK  - thin client. Rebuilt ONLY when rebasing on a new Snaptube version.
2. Cloudflare Worker (snapdragon.bbtt77290.workers.dev) - single gateway. App talks only to it.
   Holds secrets (Railway URL, EXTRACTOR_API_KEY). Serves /api/app/*, ads config, admin.
3. Railway extractor (Python FastAPI + yt-dlp + FFmpeg) - ALL download logic lives here.
   If downloads break or YouTube blocks: update THIS (yt-dlp version, cookies, clients).
   Do NOT rebuild the APK for download problems.

## Hard rules
- All app traffic goes to the Worker. No snaptube / thejeu / ad-network hosts may remain.
- Ads: the app asks the Worker for ads config; the Admin panel controls what shows.
- ONE change per commit. After each change: run scripts/verify-gates.sh, then test on a phone.
- Never edit main directly for experiments. Work on a branch; merge only when gates pass.
- Every known-good state gets a git tag (good-YYYYMMDD-<note>). Never delete tags/releases.
- Never delete or rewrite history. If something breaks: go back to the last good tag.
- Do not "fix" things not asked for. Do not add fallbacks that route to the old Snaptube code.
- Always decode the base APK fresh (no reusing an old apk_work folder).

## Rebase procedure (new Snaptube version)
1. Put new base parts in the repo, update expected size + SHA-256 in assemble-apk.sh.
2. Run patch layers in order: identity -> server redirect -> ads -> extractor.
3. After EACH layer run scripts/verify-gates.sh. A failing patch must stop the build and say which one.
4. Tag the layer when green. Only then continue.

## Status log (append, never rewrite)
- 2026-12-09: Previous builds drifted back to Snaptube look. Restarting from a clean rebase on the new base APK.
