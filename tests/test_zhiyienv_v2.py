"""10-Case Golden Test Matrix & E2E verification for Zhiyienv v2.0.0."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from zhiyienv.cli import main


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with patch("sys.stdout", buf):
        code = main(argv)
    return code, json.loads(buf.getvalue())


class TestZhiyienvV2GoldenMatrix(unittest.TestCase):
    def test_01_gha_external_binary_zero_false_unused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wf = Path(td) / ".github/workflows/ci.yml"
            wf.parent.mkdir(parents=True)
            wf.write_text(
                "jobs:\n  pr:\n    steps:\n      - env:\n"
                "          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n"
                "        run: gh pr view 1\n",
                encoding="utf-8",
            )
            code, env = _run_cli(["check", td, "--mode", "cli", "--json"])
            self.assertEqual(env["source"], "zhiyienv")
            unused = [f for f in env["findings"] if "GH_TOKEN" in f["summary"] and "not consumed" in f["summary"]]
            self.assertEqual(unused, [])

    def test_02_gha_pytest_reaches_app(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "app.py").write_text('import os\nDB = os.environ["DB_URL"]\n', encoding="utf-8")
            wf = Path(td) / ".github/workflows/ci.yml"
            wf.parent.mkdir(parents=True)
            wf.write_text(
                "jobs:\n  test:\n    steps:\n      - env:\n"
                "          DB_URL: sqlite://\n        run: pytest -q\n",
                encoding="utf-8",
            )
            code, env = _run_cli(["check", td, "--mode", "service", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(env["findings"], [])

    def test_03_compose_scoped_to_worker_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "worker.py").write_text('import os\nW = os.environ["WORKER_KEY"]\n', encoding="utf-8")
            Path(td, "api.py").write_text('import os\nA = os.environ["WORKER_KEY"]\n', encoding="utf-8")
            Path(td, "docker-compose.yml").write_text(
                "services:\n  worker:\n    environment:\n      WORKER_KEY: secret\n"
                "    command: python worker.py\n",
                encoding="utf-8",
            )
            code, env = _run_cli(["check", td, "--mode", "service", "--json"])
            self.assertEqual(code, 1)
            self.assertEqual(len(env["findings"]), 1)
            self.assertIn("api.py:2", env["findings"][0]["evidence"]["items"])

    def test_04_python_subprocess_unified_launch_edge(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "jobs").mkdir()
            Path(td, "jobs/sync.py").write_text('import os\nK = os.environ["SYNC_KEY"]\n', encoding="utf-8")
            Path(td, "runner.py").write_text(
                'import os, subprocess\n'
                'subprocess.run(["python3", "-m", "jobs.sync"], env=dict(os.environ, SYNC_KEY="1"))\n',
                encoding="utf-8",
            )
            code, env = _run_cli(["check", td, "--mode", "service", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(env["findings"], [])

    def test_05_rust_build_rs_isolated_cargo_scope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "build.rs").write_text('let _ = env::var("CC_FLAGS").unwrap();\n', encoding="utf-8")
            Path(td, ".env").write_text("CC_FLAGS=1\n", encoding="utf-8")
            code, env = _run_cli(["check", td, "--mode", "service", "--json"])
            self.assertEqual(code, 1)

    def test_06_standalone_app_dotenv_implicit_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "app.py").write_text('import os\nPORT = os.getenv("PORT", "8080")\n', encoding="utf-8")
            Path(td, ".env").write_text("PORT=8080\n", encoding="utf-8")
            code, env = _run_cli(["check", td, "--mode", "service", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(env["findings"], [])

    def test_07_readonly_check_creates_zero_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "app.py").write_text('import os\nPORT = os.getenv("PORT", "8080")\n', encoding="utf-8")
            Path(td, ".env").write_text("PORT=8080\n", encoding="utf-8")
            before = sorted(str(p.relative_to(td)) for p in Path(td).rglob("*"))
            code, _ = _run_cli(["check", td, "--mode", "service", "--json"])
            after = sorted(str(p.relative_to(td)) for p in Path(td).rglob("*"))
            self.assertEqual(code, 0)
            self.assertEqual(before, after)
            self.assertFalse((Path(td) / ".zhiyienv").exists())

    def test_08_stateless_trace_no_autoclear(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "dyn.py").write_text("import os\ndef f():\n    return dict(os.environ)\n", encoding="utf-8")
            trace_p = Path(td) / "trace.json"
            trace_p.write_text(json.dumps({"records": [{
                "key": "DYN_KEY", "caller_file": "dyn.py", "caller_line": 3,
                "caller_qualname": "f", "origin_kind": "repo_code",
                "was_set": True, "has_default": False, "default_value": None,
            }]}), encoding="utf-8")
            code, env = _run_cli(["check", td, "--mode", "service", "--trace", str(trace_p), "--json"])
            self.assertEqual(code, 1)
            self.assertTrue(any("residual_taint_checked=false" in u["reason"] for u in env["unchecked_scope"]))
            self.assertTrue(any(f["confirmed_by"] in {"rule", "unchecked"} for f in env["findings"]))

    def test_09_service_vs_cli_modes_and_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "cli_app.py").write_text('import os\nLOG = os.getenv("LOG_LEVEL", "INFO")\n', encoding="utf-8")
            c_svc, _ = _run_cli(["check", td, "--mode", "service", "--json"])
            c_cli, _ = _run_cli(["check", td, "--mode", "cli", "--json"])
            c_inv, inv = _run_cli(["inventory", td, "--json"])
            self.assertEqual(c_svc, 1)
            self.assertEqual(c_cli, 0)
            self.assertEqual(c_inv, 0)
            self.assertFalse(inv["blocking"])
            self.assertIn("LOG_LEVEL", inv["keys"])

    def test_10_legacy_root_file_exit_2_valid_envelope(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "zhiyienv.decisions.json").write_text("[]", encoding="utf-8")
            code, env = _run_cli(["check", td, "--json"])
            self.assertEqual(code, 2)
            self.assertEqual(env["source"], "zhiyienv")
            self.assertEqual(env["schema_version"], "1.0.0")
            self.assertTrue(env["unchecked_scope"])


if __name__ == "__main__":
    unittest.main()
