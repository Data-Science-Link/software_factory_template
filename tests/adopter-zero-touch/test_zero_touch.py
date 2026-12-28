"""Regression: adopter /oc overlay must not modify or delete tracked product files.

Live v0.1.14 on perspectiverse#341 overwrote .factory/DOCS.md and replaced scripts/,
then artifact-scan failed on the tracked-file diff. This test builds a mock adopter
repo with its own committed factory docs and a product script, runs overlay +
packaging + artifact-scan, and asserts zero tracked-file mutation.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(cmd, cwd, env, check=True):
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


class AdopterZeroTouchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="adopter-zero-touch-"))
        self.env = os.environ.copy()
        self.env["GIT_CONFIG_GLOBAL"] = str(self.tmp / "gitconfig")
        self.env["GIT_CONFIG_NOSYSTEM"] = "1"
        Path(self.env["GIT_CONFIG_GLOBAL"]).write_text("", encoding="utf-8")
        self.env["FACTORY_TEMPLATE_DIR"] = str(ROOT)
        self.env["OC_MODEL"] = "deepseek-ai/DeepSeek-V4-Flash-0731"
        self.env.pop("GITHUB_OUTPUT", None)
        self.env.pop("GITHUB_TOKEN", None)
        self.env.pop("GH_TOKEN", None)
        _run(["git", "config", "--global", "user.name", "t"], cwd=self.tmp, env=self.env)
        _run(["git", "config", "--global", "user.email", "t@t"], cwd=self.tmp, env=self.env)

        self.adopter = self.tmp / "adopter"
        (self.adopter / ".factory").mkdir(parents=True)
        (self.adopter / "scripts").mkdir()
        (self.adopter / "src").mkdir()
        (self.adopter / ".factory" / "DOCS.md").write_text("# Adopter docs\nkeep-me\n", encoding="utf-8")
        (self.adopter / ".factory" / "FACTORY.md").write_text("# Adopter factory\nkeep-me\n", encoding="utf-8")
        (self.adopter / ".factory" / "models.yaml").write_text(
            "models: []\n# adopter starter, no routing_rules\n", encoding="utf-8"
        )
        (self.adopter / "scripts" / "product_tool.py").write_text(
            "print('adopter product tool')\n", encoding="utf-8"
        )
        (self.adopter / "src" / "app.py").write_text("print('product')\n", encoding="utf-8")
        _run(["git", "init", "-q"], cwd=self.adopter, env=self.env)
        _run(["git", "add", "-A"], cwd=self.adopter, env=self.env)
        _run(["git", "commit", "-qm", "base"], cwd=self.adopter, env=self.env)
        self.baseline = {
            ".factory/DOCS.md": (self.adopter / ".factory" / "DOCS.md").read_bytes(),
            ".factory/FACTORY.md": (self.adopter / ".factory" / "FACTORY.md").read_bytes(),
            ".factory/models.yaml": (self.adopter / ".factory" / "models.yaml").read_bytes(),
            "scripts/product_tool.py": (self.adopter / "scripts" / "product_tool.py").read_bytes(),
        }

        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        fake = self.bin / "opencode"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'case "$1" in stats | session | export) exit 0 ;; esac\n'
            "mkdir -p src\n"
            "printf 'print(\"product\")\\nprint(\"agent edit\")\\n' > src/app.py\n"
            "printf '## What I changed and why\\n- edited src/app.py\\n'\n",
            encoding="utf-8",
        )
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)

        ctx = self.tmp / "ctx"
        ctx.mkdir()
        _run(
            [
                "python3",
                str(ROOT / "scripts" / "opencode-build-context.py"),
                "--from-json",
                str(ROOT / "tests" / "oc-context" / "approved.json"),
                "--out-dir",
                str(ctx),
            ],
            cwd=ROOT,
            env=self.env,
        )
        self.ctx = ctx

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_overlay_packaging_scan_leaves_tracked_adopter_files_untouched(self):
        env = self.env.copy()
        env["GITHUB_WORKSPACE"] = str(self.adopter)
        env["FACTORY_OVERLAY_MANIFEST"] = str(self.tmp / "manifest.txt")
        env["RUNNER_TEMP"] = str(self.tmp / "runner-temp")
        Path(env["RUNNER_TEMP"]).mkdir()

        _run(
            ["bash", str(ROOT / "scripts" / "factory-template-overlay.sh"), "install"],
            cwd=self.adopter,
            env=env,
        )

        for rel, before in self.baseline.items():
            path = self.adopter / rel
            self.assertTrue(path.is_file(), f"tracked file missing after install: {rel}")
            self.assertEqual(path.read_bytes(), before, f"tracked file mutated after install: {rel}")

        status = _run(["git", "status", "--porcelain"], cwd=self.adopter, env=env).stdout
        self.assertEqual(status.strip(), "", f"install dirtied the adopter tree:\n{status}")

        art = self.tmp / "art"
        art.mkdir()
        for item in self.ctx.iterdir():
            shutil.copy(item, art / item.name)

        env.update(
            {
                "PATH": f"{self.bin}:{env.get('PATH', '')}",
                "OC_INSTRUCTION": "/oc run",
                "OC_ISSUE_NUMBER": "7",
                "OC_ARTIFACT_DIR": str(art),
                "DEEPINFRA_API_KEY": "fake-deepinfra-key-zero-touch",
                "OC_VERIFY_SANDBOX": "none",
                "OPENCODE_STATS_FIXTURE": str(ROOT / "tests" / "opencode-capture-usage" / "stats-normal.txt"),
            }
        )
        proc = _run(
            ["bash", str(ROOT / "scripts" / "opencode-agent-run.sh")],
            cwd=self.adopter,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)

        for rel, before in self.baseline.items():
            path = self.adopter / rel
            self.assertTrue(path.is_file(), f"tracked file missing after agent-run: {rel}")
            self.assertEqual(path.read_bytes(), before, f"tracked file mutated after agent-run: {rel}")

        porcelain = _run(["git", "status", "--porcelain"], cwd=self.adopter, env=env).stdout
        self.assertNotIn(".factory/DOCS.md", porcelain)
        self.assertNotIn("scripts/product_tool.py", porcelain)

        patch = (art / "changes.patch").read_text(encoding="utf-8")
        self.assertIn("+++ b/src/app.py", patch)
        self.assertIn("agent edit", patch)
        self.assertNotIn("+++ b/.factory/DOCS.md", patch)
        self.assertNotIn("--- a/.factory/DOCS.md", patch)
        self.assertNotIn("+++ b/scripts/product_tool.py", patch)
        self.assertNotIn("--- a/scripts/product_tool.py", patch)
        self.assertNotIn("+++ b/.factory/FACTORY.md", patch)
        self.assertNotIn("--- a/.factory/FACTORY.md", patch)
        self.assertNotIn("+++ b/.factory/models.yaml", patch)
        self.assertNotIn("--- a/.factory/models.yaml", patch)

        scan = _run(
            ["bash", str(ROOT / "scripts" / "opencode-artifact-scan.sh"), str(art / "changes.patch")],
            cwd=ROOT,
            env=env,
            check=False,
        )
        self.assertEqual(scan.returncode, 0, scan.stdout)
        self.assertNotIn("forbidden path: .factory/DOCS.md", scan.stdout)


if __name__ == "__main__":
    unittest.main()
