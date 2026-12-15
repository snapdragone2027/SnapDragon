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
            "    const-class v1, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;\n"
            "    const-string v2, \"COMPAT_PATH\"\n"
            "    goto :done\n"
            "    :cond_1\n"
            "    const-class v1, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;\n"
            "    const-string v2, \"OLD_ADAPTER_PATH\"\n"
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
        self.assertIn("    .locals 10", method)
        self.assertIn("move-object v7, v6", method)
        self.assertIn("move-object v4, p0", method)
        self.assertIn("move-object v5, p1", method)
        self.assertIn('const-string v9, "com.snapdragon.customer"', method)

        branch_i = next(i for i, line in enumerate(lines) if re.fullmatch(r"\s*if-eqz v\d+, :cond_1", line))
        self.assertRegex(lines[branch_i].strip(), r"^if-eqz v\d+, :cond_1$")
        cond_i = next(i for i, line in enumerate(lines) if line.strip() == ":cond_1")
        compat_i = next(i for i, line in enumerate(lines) if '"COMPAT_PATH"' in line)
        old_i = next(i for i, line in enumerate(lines) if '"OLD_ADAPTER_PATH"' in line)
        self.assertLess(branch_i, compat_i)
        self.assertLess(compat_i, cond_i)
        self.assertLess(cond_i, old_i)

        # if-eqz: equals=true (1) falls through to Compat; false (0) jumps to :cond_1.
        for equals_result, expected_marker in ((1, "COMPAT_PATH"), (0, "OLD_ADAPTER_PATH")):
            selected = branch_i + 1 if equals_result != 0 else cond_i + 1
            _, instruction = self.next_executable(lines, selected)
            self.assertIn(expected_marker, instruction)

        for register in re.findall(r"\bv(\d+)\b", method):
            self.assertLess(int(register), 12)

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
