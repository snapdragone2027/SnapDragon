#!/usr/bin/env python3
"""Wire the existing About-screen update control to SnapDragon's Cloudflare-backed updater."""
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
if not manifest.is_file():
    raise SystemExit("Decoded AndroidManifest.xml not found")

# apktool may place a class in smali/, smali_classes2/, smali_classes3/, etc.
# Resolve the activity by its declared descriptor, never by assuming a dex number.
expected_descriptor = "Lcom/snapdragon/customer/user/activity/MeAboutActivity;"
candidates = []
for tree in sorted(root.glob("smali*")):
    if not tree.is_dir():
        continue
    for candidate in tree.rglob("MeAboutActivity.smali"):
        source = candidate.read_text(encoding="utf-8")
        if re.search(r"(?m)^\\.class\\s+[^\\n]*" + re.escape(expected_descriptor), source):
            candidates.append(candidate)

if len(candidates) != 1:
    found = ", ".join(str(p.relative_to(root)) for p in candidates) or "none"
    raise SystemExit(
        "Expected exactly one SnapDragon MeAboutActivity class across all Smali dex folders; "
        f"found {len(candidates)} ({found})."
    )
about = candidates[0]

text = about.read_text(encoding="utf-8")
def replace_method(source, signature, body):
    pattern = re.compile(r"(?ms)^\.method [^\n]*" + re.escape(signature) + r"\n.*?^\.end method")
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one method {signature}, found {len(matches)}")
    return source[:matches[0].start()] + body + source[matches[0].end():]

text = replace_method(text, "c1()V", """.method public final c1()V
    .locals 0
    invoke-static {p0}, Lcom/snapdragon/customer/updater/GitHubUpdater;->start(Landroid/app/Activity;)V
    return-void
.end method""")
text = replace_method(text, "Z0()V", """.method public final Z0()V
    .locals 0
    return-void
.end method""")
text = re.sub(
    r"(?m)^\s*invoke-virtual \{p0\}, Lcom/snapdragon/customer/user/activity/MeAboutActivity;->Z0\(\)V\s*\n",
    "",
    text
)
about.write_text(text, encoding="utf-8")

xml = manifest.read_text(encoding="utf-8")
permission = '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n'
if "android.permission.REQUEST_INSTALL_PACKAGES" not in xml:
    app = re.search(r"(?m)^\s*<application\b", xml)
    if not app:
        raise SystemExit("Manifest application element not found")
    xml = xml[:app.start()] + permission + xml[app.start():]
receiver = '        <receiver android:name="com.snapdragon.customer.updater.GitHubUpdater$InstallResultReceiver" android:enabled="true" android:exported="false" />\n'
if "GitHubUpdater$InstallResultReceiver" not in xml:
    app_end = re.search(r"(?m)^\s*</application>", xml)
    if not app_end:
        raise SystemExit("Manifest application closing element not found")
    xml = xml[:app_end.start()] + receiver + xml[app_end.start():]
manifest.write_text(xml, encoding="utf-8")
print("Existing About update control now uses GitHubUpdater; About auto-check disabled; installer receiver registered.")
