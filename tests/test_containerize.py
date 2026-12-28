"""Unit tests for the containerize skill, templates, and verify-stack.sh."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTAINERIZE_DIR = REPO_ROOT / "skills" / "containerize"
VERIFY = CONTAINERIZE_DIR / "scripts" / "verify-stack.sh"
TEMPLATES = CONTAINERIZE_DIR / "assets" / "templates"


class TestContainerizeSkill(unittest.TestCase):
    def test_skill_frontmatter_and_sections(self):
        skill = (CONTAINERIZE_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith("---\n"))
        self.assertIn("name: containerize\n", skill)
        self.assertIn("description:", skill)
        self.assertIn("license: MIT\n", skill)
        self.assertIn("scan-coverage", skill)
        self.assertIn("image-builder", skill)

    def test_executable_bits_and_shell_syntax(self):
        for script in (VERIFY, TEMPLATES / "image-builder", TEMPLATES / "restore-test"):
            self.assertTrue(script.is_file(), f"Missing script {script}")
            self.assertTrue(os.access(script, os.X_OK), f"Script must be executable: {script}")
            r = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{script.name}: {r.stderr}")

    def test_templates_verify_good_stacks(self):
        for df_name in (
            "Dockerfile.go-static",
            "Dockerfile.alpine-apk-merge",
            "Dockerfile.python-minimal",
        ):
            with tempfile.TemporaryDirectory() as tmp:
                stack = Path(tmp) / "app"
                stack.mkdir()
                shutil.copy(TEMPLATES / df_name, stack / "Dockerfile")
                shutil.copy(TEMPLATES / "docker-compose.yml", stack / "docker-compose.yml")
                shutil.copy(TEMPLATES / "image-builder", stack / "image-builder")
                shutil.copy(TEMPLATES / "restore-test", stack / "restore-test")
                (stack / "image-builder").chmod(0o755)
                (stack / "restore-test").chmod(0o755)

                r = subprocess.run(["bash", str(VERIFY), str(stack)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{df_name}: {r.stderr + r.stdout}")

    def test_verify_rejects_unhardened_stack(self):
        with tempfile.TemporaryDirectory() as tmp:
            stack = Path(tmp) / "badapp"
            stack.mkdir()
            (stack / "Dockerfile").write_text("FROM alpine:3.23\nUSER root\n", encoding="utf-8")
            (stack / "docker-compose.yml").write_text(
                "services:\n  app:\n    image: app:latest\n",
                encoding="utf-8",
            )
            (stack / "image-builder").write_text("#!/usr/bin/env bash\necho hi\n", encoding="utf-8")
            # Intentionally leave image-builder non-executable.
            r = subprocess.run(["bash", str(VERIFY), str(stack)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("must be executable", r.stderr)
            self.assertIn("must not be root", r.stderr)
            self.assertIn("read_only: true", r.stderr)


if __name__ == "__main__":
    unittest.main()
