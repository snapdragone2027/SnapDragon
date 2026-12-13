# SnapDragon Protobuf patch v13 — integration notes

- Branch: `v13-protobuf-patch-integration`
- Base: `rebase-new-base`
- Integration point: immediately after the fresh Apktool decode in `patch.sh`.
- Gate 1: `python3 -m unittest -v scripts/test_patch_tab_response_v13.py` (31 tests).
- Gate 2: schema-aware patcher runs against `apk_work/assets` only.
- Gate 3: every target parses, old host count is zero, and replacement count is exactly 41.
- The v13 transaction lock is stored beside the assets directory, never inside packaged APK assets.
- No source APK, original base parts, `main`, tags, releases, or production assets are modified by this integration.

## Real-base evidence

Original APK SHA-256:
`4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb`

All six original Protobuf asset hashes were checked before patching. The real-base integration test passed on isolated copies: 6/6 files, 41/41 URI host replacements, and the source APK hash remained unchanged.

The unit suite emits Python `ResourceWarning` messages from test-fixture file handles, but exits successfully with all 31 tests passing. This warning does not alter the patcher output; fixture cleanup remains a follow-up quality improvement.
