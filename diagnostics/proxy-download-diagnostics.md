# Proxy download diagnostics

The customer APK includes diagnostic logging in `extractor/RailwayVideoExtractor.java` inside `proxyDownloadUrlIfAvailable(String)`.

Logcat tag: `SnapDragonRailway`

Expected markers:
- `PROXY_CHECK_ENTER` — method entry and direct URL presence/length.
- `PROXY_CHECK_REQUEST` — relay probe is being sent.
- `PROXY_CHECK_RESPONSE` — HTTP status and content type.
- `PROXY_CHECK_RETURN_PROXY_URL` — relay accepted the media URL.
- `PROXY_CHECK_RETURN_NULL` — reason for every null return (`NULL_DIRECT_URL`, `NON_HTTPS_DIRECT_URL`, `RELAY_REJECTED`, or `EXCEPTION`).

The direct media URL itself is intentionally not written to logs.
