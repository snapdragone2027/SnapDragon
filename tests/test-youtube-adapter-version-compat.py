#!/usr/bin/env python3
"""Regression test for the namespace-migrated YouTube adapter compatibility patch."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "scripts" / "patch-youtube-adapter-version-compat.py"

class AdapterPatchRegressionTest(unittest.TestCase):
    def test_modern_adapter_guard_is_inserted_after_namespace_migration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            smali = root / "smali_classes4" / "com" / "snaptube" / "dataadapter" / "plugin"
            smali.mkdir(parents=True)
            target = smali / "YouTubeDataAdapterProxy$Factory.smali"
            target.write_text(
                ".class public Lcom/snapdragon/dataadapter/plugin/YouTubeDataAdapterProxy$Factory;\n"
                ".super Ljava/lang/Object;\n"
                ".method public static create(Landroid/content/Context;)Lcom/snapdragon/dataadapter/IBaseYouTubeDataAdapter;\n"
                "    .locals 9\n"
                "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\n"
                "\n"
                "    .line 93\n"
                "    const-class v0, Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;\n"
                "    const-class v1, Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;\n"
                "    goto :cond_1\n"
                "    :cond_1\n"
                "    return-object v0\n"
                ".end method\n",
                encoding="utf-8",
            )
            first = subprocess.run(
                [sys.executable, str(PATCH), str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            patched = target.read_text(encoding="utf-8")
            self.assertEqual(patched.count('const-string v8, "com.snapdragon.customer"'), 1)
            self.assertEqual(patched.count("if-nez v7, :cond_1"), 1)
            second = subprocess.run(
                [sys.executable, str(PATCH), str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("already exists", second.stderr)

if __name__ == "__main__":
    unittest.main()
