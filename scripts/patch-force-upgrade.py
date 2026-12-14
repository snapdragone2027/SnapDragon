#!/usr/bin/env python3
"""Neutralize SnapTube force-upgrade flow after namespace migration.

Patches:
  - selfupgrade/force/a.smali:
      * s(Context, UpgradeConfig, String) -> returns false
      * n(Context, UpgradeConfig, String) -> no-op
  - selfupgrade/incremental_upgrade/UpgradeConfig.smali:
      * isStrictForceUpdate() -> returns false
"""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: patch-force-upgrade.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

# Locate force/a.smali (may be in any smali_classes* tree)
force_a_candidates = sorted(root.glob("smali*/com/snapdragon/customer/selfupgrade/force/a.smali"))
if len(force_a_candidates) != 1:
    raise SystemExit(f"Expected exactly one force/a.smali, found {len(force_a_candidates)}: {force_a_candidates}")
force_a = force_a_candidates[0]

# Locate UpgradeConfig.smali
upgrade_config_candidates = sorted(root.glob("smali*/com/snapdragon/customer/selfupgrade/incremental_upgrade/UpgradeConfig.smali"))
if len(upgrade_config_candidates) != 1:
    raise SystemExit(f"Expected exactly one UpgradeConfig.smali, found {len(upgrade_config_candidates)}: {upgrade_config_candidates}")
upgrade_config = upgrade_config_candidates[0]


def replace_method_return_const(path: Path, signature_prefix: str, return_value: str) -> None:
    """Replace a method body with 'const/4 v0, <value>; return v0' or 'return-void'."""
    source = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?m)^" + re.escape(signature_prefix) + r"[^\n]*\n(.*?)^\.end method\s*$",
        re.DOTALL,
    )
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(
            f"Expected exactly one method matching {signature_prefix!r} in {path}, found {len(matches)}"
        )
    m = matches[0]
    header = source[m.start():source.find("\n", m.start())]
    if return_value == "void":
        new_body = (
            header + "\n"
            "    .locals 0\n"
            "\n"
            "    return-void\n"
            ".end method"
        )
    else:
        new_body = (
            header + "\n"
            "    .locals 1\n"
            "\n"
            f"    const/4 v0, {return_value}\n"
            "\n"
            "    return v0\n"
            ".end method"
        )
    new_source = source[:m.start()] + new_body + source[m.end():]
    path.write_text(new_source, encoding="utf-8")
    print(f"PATCHED {path.relative_to(root)}: {signature_prefix}")


# Patch force/a.smali: s() returns false, n() is a no-op
replace_method_return_const(force_a, ".method public final s(", "0x0")
replace_method_return_const(force_a, ".method public final n(", "void")

# Patch UpgradeConfig.smali: isStrictForceUpdate() returns false
replace_method_return_const(upgrade_config, ".method public isStrictForceUpdate(", "0x0")

# Verify s() no longer references the original force logic
final_src = force_a.read_text(encoding="utf-8")
s_match = re.search(r"(?ms)^\.method public final s\([^)]*\)Z\s*\n(.*?)^\.end method", final_src)
if not s_match:
    raise SystemExit("force/a.smali: s() method not found after patch")
s_body = s_match.group(1)
if "isStrictForceUpdate" in s_body or "isApkExist" in s_body or "isStrongUpdate" in s_body:
    raise SystemExit("force/a.smali: s() still contains original force logic")

n_match = re.search(r"(?ms)^\.method public final n\([^)]*\)V\s*\n(.*?)^\.end method", final_src)
if not n_match:
    raise SystemExit("force/a.smali: n() method not found after patch")
n_body = n_match.group(1)
if "ForceUpdateActivity" in n_body:
    raise SystemExit("force/a.smali: n() still references ForceUpdateActivity")

print("Force-upgrade neutralization applied successfully.")
