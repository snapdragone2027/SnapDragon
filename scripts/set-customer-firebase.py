#!/usr/bin/env python3
"""Apply the registered SnapDragon customer Firebase app configuration to decoded APK resources."""
from pathlib import Path
import html, json, re, sys

root = Path(sys.argv[1])
config_path = Path("firebase/google-services.customer.json")
cfg = json.loads(config_path.read_text(encoding="utf-8"))
project = cfg["project_info"]
clients = cfg.get("client", [])
# The Firebase project may register multiple Android apps (for example, client
# and customer). Select the one whose package exactly matches this APK.
matching = [
    item for item in clients
    if item.get("client_info", {}).get("android_client_info", {}).get("package_name")
    == "com.snapdragon.customer"
]
if len(matching) != 1:
    packages = [
        item.get("client_info", {}).get("android_client_info", {}).get("package_name")
        for item in clients
    ]
    raise SystemExit(
        "Expected exactly one Firebase client for com.snapdragon.customer; "
        f"found {len(matching)}. Registered packages: {packages}"
    )
client = matching[0]
info = client["client_info"]
app_id = info["mobilesdk_app_id"]
if not app_id.startswith("1:" + project["project_number"] + ":android:"):
    raise SystemExit("Firebase app ID does not belong to the configured project")
api_keys = client.get("api_key", [])
if not api_keys or not api_keys[0].get("current_key"):
    raise SystemExit("Firebase API key missing")
api_key = api_keys[0]["current_key"]
values = {
    "google_app_id": app_id,
    "google_api_key": api_key,
    "gcm_defaultSenderId": project["project_number"],
    "project_id": project["project_id"],
    "google_storage_bucket": project.get("storage_bucket", ""),
    "firebase_database_url": "",  # Remove the legacy SnapTube Realtime Database endpoint.
}
optional = {"google_crash_reporting_api_key": api_key}
xml_files = sorted((root / "res").glob("values*/*.xml"))
if not xml_files:
    raise SystemExit("Decoded APK has no Android values XML resources")
found = {key: 0 for key in values}
for path in xml_files:
    source = path.read_text(encoding="utf-8")
    updated = source
    for key, value in {**values, **optional}.items():
        escaped = html.escape(value, quote=False)
        patterns = (
            re.compile(r'(<string\b(?=[^>]*\bname=["\']' + re.escape(key) + r'["\'])[^>]*>)(.*?)(</string>)', re.S),
            re.compile(r'(<item\b(?=[^>]*\bname=["\']' + re.escape(key) + r'["\'])(?=[^>]*\btype=["\']string["\'])[^>]*>)(.*?)(</item>)', re.S),
        )
        for pattern in patterns:
            def repl(match):
                if key in found:
                    found[key] += 1
                return match.group(1) + escaped + match.group(3)
            updated = pattern.sub(repl, updated)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
missing = [key for key, count in found.items() if count == 0]
if missing:
    target = root / "res/values/snapdragon-firebase.xml"
    entries = "".join(
        f'    <string name="{key}" translatable="false">{html.escape(values[key], quote=False)}</string>' + "\n"
        for key in missing
    )
    target.write_text('<?xml version="1.0" encoding="utf-8"?>' + "\n<resources>\n" + entries + '</resources>' + "\n", encoding="utf-8")
    for key in missing:
        found[key] = 1
print("Firebase customer config applied:", ", ".join(f"{key}={count}" for key, count in found.items()))
