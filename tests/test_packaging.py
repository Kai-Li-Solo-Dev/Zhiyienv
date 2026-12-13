"""Verify `zhiyienv` package namespace isolation against colliding user modules."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class ZhiyienvPackagingIsolationTest(unittest.TestCase):
    def test_hostile_user_model_and_cli_in_cwd_do_not_break_zhiyienv(self):
        with tempfile.TemporaryDirectory(prefix="zhiyienv_iso_") as user_dir:
            with open(os.path.join(user_dir, "model.py"), "w", encoding="utf-8") as fh:
                fh.write('raise RuntimeError("USER MODEL COLLISION")\n')
            with open(os.path.join(user_dir, "cli.py"), "w", encoding="utf-8") as fh:
                fh.write('raise RuntimeError("USER CLI COLLISION")\n')
            with open(os.path.join(user_dir, "app.py"), "w", encoding="utf-8") as fh:
                fh.write('import os\nx = os.environ["ISOLATED_VAR"]\n')

            env = dict(os.environ)
            env["PYTHONPATH"] = str(REPO_ROOT)
            proc = subprocess.run(
                [sys.executable, "-m", "zhiyienv", "check", ".", "--json"],
                cwd=user_dir,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1, proc.stderr)
            report = json.loads(proc.stdout)
            found = {(v["boundary"], v["var"]): v["verdict"] for v in report["verdicts"]}
            self.assertEqual(found.get(("app_runtime", "ISOLATED_VAR")), "missing_declaration")

    def test_import_zhiyienv_does_not_leak_internal_modules_into_sys_modules(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT)
        code = (
            "import sys, zhiyienv\n"
            "res = zhiyienv.run_cli(['check', '.'])\n"
            "leaked = [m for m in ('model', 'cli', 'store', 'core_reconcile') if m in sys.modules]\n"
            "assert not leaked, f'leaked: {leaked}'\n"
            "print('OK')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "OK")


if __name__ == "__main__":
    unittest.main()
