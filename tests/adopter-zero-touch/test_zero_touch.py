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
import sys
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
            'case "${1:-}" in\n'
            "session)\n"
            '  shift; [ "${1:-}" = list ] && { printf \'[{"id":"ses_zero_touch"}]\\n\'; exit 0; }\n'
            "  exit 0 ;;\n"
            "export)\n"
            "  shift; shift\n"
            '  while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done\n'
            '  cat "${FAKE_EXPORT_PATH:?}"\n'
            "  exit 0 ;;\n"
            "stats) exit 0 ;;\n"
            "esac\n"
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
                "FAKE_EXPORT_PATH": str(ROOT / "tests" / "factory-usage" / "opencode-export-session-1.json"),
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

    def test_run_record_from_adopter_cwd_without_template_scripts(self):
        """Record job must load factory-validate-run.py from the template scripts dir."""
        self.assertFalse(
            (self.adopter / "scripts" / "factory-validate-run.py").exists(),
            "mock adopter must not ship the template validator",
        )
        art = self.tmp / "record-art"
        (art / "usage").mkdir(parents=True)
        (art / "spec.md").write_text(
            (ROOT / "factory" / "specs" / "issue-133.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        for src in sorted((ROOT / "tests" / "factory-usage").glob("opencode-export-session-*.json")):
            (art / "usage" / src.name).write_bytes(src.read_bytes())
        usage = _run(
            ["python3", str(ROOT / "scripts" / "factory-usage.py"), *sorted(str(p) for p in (art / "usage").glob("*.json"))],
            cwd=ROOT,
            env=self.env,
        )
        (art / "usage.json").write_text(usage.stdout, encoding="utf-8")
        (art / "run-start.json").write_text(
            '{"run_id":"gha-52375049987-1","model_id":"Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo",'
            '"predicted_cost_usd":0.19,"prior_spend_usd":0.0,"cap_usd":1.0}\n',
            encoding="utf-8",
        )
        head = _run(["git", "rev-parse", "HEAD"], cwd=self.adopter, env=self.env).stdout.strip()
        env = self.env.copy()
        env.update(
            {
                "OC_ARTIFACT_DIR": str(art),
                "GITHUB_REPOSITORY": "Data-Science-Link/perspectiverse",
                "GITHUB_RUN_ID": "52375049987",
                "GITHUB_RUN_ATTEMPT": "1",
                "OC_STARTED_AT": "2026-12-28T17:00:00Z",
                "OC_ENDED_AT": "2026-12-28T17:04:10Z",
                "OC_BASE_SHA": head,
                "OC_HEAD_SHA": head,
                "OC_OUTCOME": "failed",
                "FACTORY_RUNS_DIR": str(self.tmp / "runs"),
                "FACTORY_TEMPLATE_DIR": str(ROOT),
            }
        )
        record = _run(
            [
                "python3",
                str(ROOT / "scripts" / "factory-run-record.py"),
                "--artifact-dir",
                str(art),
            ],
            cwd=self.adopter,
            env=env,
            check=False,
        )
        self.assertEqual(record.returncode, 0, record.stdout)
        self.assertIn('"run_id": "gha-52375049987-1"', record.stdout)
        self.assertNotIn("FileNotFoundError", record.stdout)

        end = _run(
            ["bash", str(ROOT / "scripts" / "factory-run-end.sh")],
            cwd=self.adopter,
            env=env,
            check=False,
        )
        self.assertEqual(end.returncode, 0, end.stdout)
        written = Path(end.stdout.strip().splitlines()[-1])
        self.assertTrue(written.is_file(), end.stdout)
        body = written.read_text(encoding="utf-8")
        self.assertIn('"run_id": "gha-52375049987-1"', body)

    def test_verify_uses_configured_python_venv_and_leaves_tree_clean(self):
        """Verification must use setup-python + an isolated venv, not bare system python."""
        (self.adopter / "tests").mkdir()
        (self.adopter / "tests" / "test_needs_pytest.py").write_text(
            "import pytest\n\ndef test_ok():\n    assert pytest.__version__\n",
            encoding="utf-8",
        )
        (self.adopter / "requirements-dev.txt").write_text("pytest\n", encoding="utf-8")
        _run(["git", "add", "-A"], cwd=self.adopter, env=self.env)
        _run(["git", "commit", "-qm", "pytest fixture"], cwd=self.adopter, env=self.env)

        spec = self.tmp / "verify-spec.md"
        spec.write_text(
            "## Verification\n```bash\npython -m pytest tests/test_needs_pytest.py -q\n```\n",
            encoding="utf-8",
        )
        py = Path(sys.executable).resolve()
        env = self.env.copy()
        env["OC_VERIFY_SANDBOX"] = "none"
        if py.parent.name == "bin":
            env["pythonLocation"] = str(py.parent.parent)
        # Keep the configured interpreter on PATH; the old harness reset PATH and dropped it.
        env["PATH"] = f"{py.parent}:{env.get('PATH', '')}"
        out = self.tmp / "verify-evidence.md"
        proc = _run(
            [
                "bash",
                str(ROOT / "scripts" / "opencode-verify.sh"),
                "--spec",
                str(spec),
                "--base",
                str(self.adopter),
                "--out",
                str(out),
                "--timeout",
                "180",
            ],
            cwd=self.adopter,
            env=env,
            check=False,
        )
        evidence = out.read_text(encoding="utf-8") if out.is_file() else proc.stdout
        self.assertEqual(proc.returncode, 0, proc.stdout + evidence)
        self.assertIn("PASS: every command exited 0", evidence)
        self.assertIn("Venv:", evidence)
        self.assertRegex(evidence, r"(?m)^Deps: \d+s via (uv|pip); cache /tmp/")
        self.assertNotIn("No module named pytest", evidence)
        self.assertNotIn("/usr/bin/python3, 3.14", evidence)
        self.assertFalse((self.adopter / ".venv").exists())
        self.assertFalse((self.adopter / "venv").exists())
        self.assertFalse((self.adopter / ".cache").exists())
        self.assertFalse((self.adopter / "oc-verify-uv-cache").exists())
        self.assertFalse((self.adopter / "oc-verify-pip-cache").exists())
        status = _run(["git", "status", "--porcelain"], cwd=self.adopter, env=env).stdout
        self.assertEqual(status.strip(), "", f"verification dirtied the adopter tree:\n{status}")

    def test_verify_cache_dir_inside_adopter_tree_is_relocated(self):
        """A cache path inside the adopter checkout must be ignored (#372)."""
        poison = self.adopter / "in-tree-cache"
        poison.mkdir()
        spec = self.tmp / "verify-cache-spec.md"
        spec.write_text("## Verification\n```bash\npython -c 'print(1)'\n```\n", encoding="utf-8")
        env = self.env.copy()
        env["OC_VERIFY_SANDBOX"] = "none"
        env["UV_CACHE_DIR"] = str(poison)
        env["PIP_CACHE_DIR"] = str(poison)
        out = self.tmp / "verify-cache-evidence.md"
        proc = _run(
            [
                "bash",
                str(ROOT / "scripts" / "opencode-verify.sh"),
                "--spec",
                str(spec),
                "--base",
                str(self.adopter),
                "--out",
                str(out),
                "--timeout",
                "60",
            ],
            cwd=self.adopter,
            env=env,
            check=False,
        )
        evidence = out.read_text(encoding="utf-8") if out.is_file() else proc.stdout
        self.assertEqual(proc.returncode, 0, proc.stdout + evidence)
        self.assertIn("PASS: every command exited 0", evidence)
        self.assertEqual(list(poison.iterdir()), [])
        status = _run(["git", "status", "--porcelain"], cwd=self.adopter, env=env).stdout
        self.assertEqual(status.strip(), "", f"verification dirtied the adopter tree:\n{status}")


if __name__ == "__main__":
    unittest.main()
