#!/usr/bin/env python3
"""Regression tests for adapter branch routing, invoke/move-result adjacency, and registers."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "scripts" / "patch-youtube-adapter-version-compat.py"


class AdapterPatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        folder = self.root / "smali_classes4/com/snaptube/dataadapter/plugin"
        folder.mkdir(parents=True)
        self.target = folder / "YouTubeDataAdapterProxy$Factory.smali"
        self.target.write_text(
            ".class public Lcom/snapdragon/dataadapter/plugin/YouTubeDataAdapterProxy$Factory;\n"
            ".super Ljava/lang/Object;\n"
            ".method public static create(Lo/io7;Lcom/snaptube/dataadapter/youtube/SessionStore;)Lcom/snaptube/dataadapter/IBaseYouTubeDataAdapter;\n"
            "    .locals 7\n"
            "    move-object v4, v7\n"
            "    move-object v5, v8\n"
            "    move-object v6, p0\n"
            "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\n"
            "    move-result v0\n"
            "    .line 93\n"
            "    const/4 v0, 0x0\n"
            "    new-array v1, v1, [Ljava/lang/Class;\n"
            "    const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;\n"
            "    aput-object v2, v1, v0\n"
            "    new-instance v0, Lcom/snapdragon/dataadapter/plugin/YouTubeDataAdapterProxy;\n"
            "    invoke-static {p0, v1, v0}, Ljava/lang/reflect/Proxy;->newProxyInstance(Ljava/lang/ClassLoader;[Ljava/lang/Class;Ljava/lang/reflect/InvocationHandler;)Ljava/lang/Object;\n"
            "    move-result-object p0\n"
            "    check-cast p0, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;\n"
            "    check-cast p0, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;\n"
            "    goto :done\n"
            "    :cond_1\n"
            "    const/4 v1, 0x1\n"
            "    new-array v1, v1, [Ljava/lang/Class;\n"
            "    const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;\n"
            "    aput-object v2, v1, v0\n"
            "    new-instance v0, Lcom/snapdragon/dataadapter/plugin/LegacyYouTubeDataAdapterProxy;\n"
            "    invoke-static {p0, v1, v0}, Ljava/lang/reflect/Proxy;->newProxyInstance(Ljava/lang/ClassLoader;[Ljava/lang/Class;Ljava/lang/reflect/InvocationHandler;)Ljava/lang/Object;\n"
            "    move-result-object v1\n"
            "    check-cast v1, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;\n"
            "    :done\n"
            "    return-object v1\n"
            ".end method\n",
            encoding="utf-8",
        )

    def run_patch(self):
        return subprocess.run(
            [sys.executable, str(PATCH), str(self.root)],
            capture_output=True, text=True, check=False,
        )

    @staticmethod
    def next_executable(lines, index):
        for i in range(index, len(lines)):
            value = lines[i].strip()
            if not value or value.startswith("#") or value.startswith(".line "):
                continue
            return i, value
        raise AssertionError("No executable instruction found")

    def test_pair_registers_and_both_package_routes(self):
        result = self.run_patch()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        source = self.target.read_text(encoding="utf-8")
        method = re.search(r"(?ms)^\.method public static create\(.*?^\.end method$", source).group(0)
        lines = method.splitlines()
        invoke_i = next(i for i, line in enumerate(lines) if line.strip() == "invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I")
        _, following = self.next_executable(lines, invoke_i + 1)
        self.assertEqual(following, "move-result v0")
        self.assertIn("    .locals 11", method)
        self.assertIn("move-object v7, v6", method)
        self.assertIn("move-object v4, p0", method)
        self.assertIn("move-object v5, p1", method)
        self.assertIn('const-string v9, "com.snapdragon.customer"', method)
        self.assertIn("const/4 v1, 0x2", method)
        self.assertIn("const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;", method)
        self.assertIn("const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;", method)
        self.assertIn("const/4 v10, 0x1", method)
        self.assertIn("aput-object v2, v1, v10", method)
        self.assertIn("check-cast p0, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;", method)

        branch_i = next(i for i, line in enumerate(lines) if re.fullmatch(r"\s*if-eqz v\d+, :cond_1", line))
        self.assertRegex(lines[branch_i].strip(), r"^if-eqz v\d+, :cond_1$")
        cond_i = next(i for i, line in enumerate(lines) if line.strip() == ":cond_1")
        smali = method
        assert "if-eqz" in smali, "Branch must use if-eqz (SnapDragon falls through to Compat)"
        assert "if-nez" not in smali, "Old if-nez must not remain"

        # After if-eqz and before :cond_1, SnapDragon falls through to Compat.
        fall_through_start = smali.index("if-eqz")
        label_match = re.search(r"\n\s*:cond_1\s*\n", smali)
        assert label_match is not None, "Missing standalone :cond_1 label"
        cond_1_start = label_match.start()
        fall_through = smali[fall_through_start:cond_1_start]
        compat_pos = fall_through.find("IYouTubeDataAdapterCompat;")
        legacy_entry = fall_through.find("const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;")
        assert compat_pos >= 0, "SnapDragon fall-through must use IYouTubeDataAdapterCompat"
        assert legacy_entry > compat_pos, "SnapDragon fall-through must add IYouTubeDataAdapter after Compat"
        assert "aput-object v2, v1, v10" in fall_through, "Legacy interface must be inserted at array index one"

        # :cond_1 is the non-SnapDragon path and its original proxy must remain unchanged.
        cond_1_section = smali[cond_1_start:]
        assert "IYouTubeDataAdapter;" in cond_1_section, "Non-SnapDragon path must use IYouTubeDataAdapter"
        assert "new-array v1, v1, [Ljava/lang/Class;" in cond_1_section
        assert "aput-object v2, v1, v0" in cond_1_section
        assert "LegacyYouTubeDataAdapterProxy" in cond_1_section
        assert "Ljava/lang/reflect/Proxy;->newProxyInstance(" in cond_1_section

        for register in re.findall(r"\bv(\d+)\b", method):
            self.assertLess(int(register), 13)

    def test_missing_compat_array_insertion_is_rejected(self):
        original = self.target.read_text(encoding="utf-8")
        self.target.write_text(original.replace(
            "    aput-object v2, v1, v0\n", "    nop\n", 1
        ), encoding="utf-8")
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found 0", result.stderr)

    def test_duplicate_compat_array_insertions_are_rejected(self):
        original = self.target.read_text(encoding="utf-8")
        needle = (
            "    const-class v2, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;\n"
            "    aput-object v2, v1, v0\n"
        )
        self.assertIn(needle, original)
        self.target.write_text(original.replace(needle, needle + needle), encoding="utf-8")
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found 2", result.stderr)

    def test_nonzero_compat_array_index_is_rejected(self):
        original = self.target.read_text(encoding="utf-8")
        self.target.write_text(original.replace(
            "    aput-object v2, v1, v0\n",
            "    aput-object v2, v1, v3\n", 1
        ), encoding="utf-8")
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found 0", result.stderr)

    def test_patch_sh_keeps_critical_safety_gates(self):
        """Verify the real build and release safety gates, not a retired DIAG."""
        patch_sh = (REPO / "patch.sh").read_text(encoding="utf-8")

        # These safety-critical patchers must remain wired into the APK pipeline.
        required_patch_commands = [
            'python3 scripts/patch-force-upgrade.py "$WORK_DIR"',
            'python3 scripts/patch_tab_response.py "$WORK_DIR/assets"',
        ]
        for command in required_patch_commands:
            self.assertIn(command, patch_sh, f"Missing patch.sh safety command: {command}")

        # Verification and signed-APK audit are workflow steps, not patch.sh labels.
        workflow = (REPO / ".github/workflows/customer-apk-release.yml").read_text(encoding="utf-8")
        required_workflow_gates = [
            "Verify force-upgrade neutralization",
            "Verify protobuf tab_response patch",
            "Test YouTube adapter compatibility patch after namespace migration",
            "Audit signed APK for all six retired SnapTube domains",
        ]
        for gate in required_workflow_gates:
            self.assertIn(gate, workflow, f"Missing release workflow safety gate: {gate}")

    def test_duplicate_guard_is_rejected(self):
        self.assertEqual(self.run_patch().returncode, 0)
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)

    def test_missing_move_result_is_rejected(self):
        original = self.target.read_text(encoding="utf-8")
        self.target.write_text(original.replace("move-result v0\n", "const/4 v0, 0x0\n"))
        result = self.run_patch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not immediately followed", result.stderr)


if __name__ == "__main__":
    unittest.main()
