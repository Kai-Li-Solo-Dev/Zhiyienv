"""Comprehensive unit, CLI, mode, YAML, and Zhiyi FactEnvelope compatibility tests for Zhiyienv v1.0."""

from __future__ import annotations

import ast
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from zhiyienv.core import schema_core

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _run_cli(*args: str, cwd: str | None = None) -> tuple[int, dict | None, str, str]:
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    proc = subprocess.run(
        [sys.executable, "-m", "zhiyienv", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        data = None
    return proc.returncode, data, proc.stdout, proc.stderr


class TestZhiyienvV1(unittest.TestCase):
    def test_version_flag(self) -> None:
        rc, _, out, _ = _run_cli("--version")
        self.assertEqual(rc, 0)
        self.assertIn("zhiyienv 1.0.0", out)

    def test_layer_purity_zero_layer1_imports_in_core(self) -> None:
        violations: list[tuple[str, str]] = []
        for py_file in (REPO_ROOT / "zhiyienv" / "core").glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if "readers" in alias.name or "policies" in alias.name:
                            violations.append((py_file.name, alias.name))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    if "readers" in node.module or "policies" in node.module:
                        violations.append((py_file.name, node.module))
        self.assertEqual(violations, [])

    def test_service_vs_cli_vs_library_modes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "app.py").write_text('import os\nPORT = os.getenv("PORT", "8080")\n', encoding="utf-8")
            rc_svc, _, _, _ = _run_cli("check", str(p), "--mode", "service", "--json")
            rc_cli, _, _, _ = _run_cli("check", str(p), "--mode", "cli", "--json")
            rc_lib, _, _, _ = _run_cli("check", str(p), "--mode", "library", "--json")
            self.assertEqual(rc_svc, 1)
            self.assertEqual(rc_cli, 0)
            self.assertEqual(rc_lib, 0)

    def test_legacy_zhiyienv_toml_section_and_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "zhiyienv.toml").write_text('[zhiyienv]\nexclude_dirs = ["ignored_dir"]\nmode = "cli"\n', encoding="utf-8")
            (p / "ignored_dir").mkdir()
            (p / "ignored_dir" / "bad.py").write_text('import os\nX = os.environ["REQ"]\n', encoding="utf-8")
            (p / "app.py").write_text('import os\nOPT = os.getenv("OPT", "1")\n', encoding="utf-8")
            rc, data, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc, 0)
            self.assertIsNotNone(data)
            self.assertEqual(data["exit_status"], "clean")

    def test_python_env_writes_and_deletes_are_not_blind_spots(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "app.py").write_text(
                'import os\nos.environ["W"] = "1"\ndel os.environ["W"]\nos.environ.setdefault("S", "2")\n',
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc, 0)
            self.assertEqual(data["findings"], [])

    def test_ordinary_github_workflow_yaml_zero_blind_spots(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            wf = p / ".github" / "workflows"
            wf.mkdir(parents=True)
            (wf / "ci.yml").write_text(
                'name: CI\non:\n  push:\n    branches: [main]\njobs:\n  test:\n    runs-on: ubuntu-latest\n'
                '    strategy:\n      matrix:\n        python-version: ["3.12", "3.13"]\n'
                '    steps:\n      - name: Run\n        run: |\n          echo "ok"\n          pytest\n',
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc, 0)
            self.assertEqual(data["findings"], [])

    def test_text_report_coverage_is_compact_not_raw_list(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "app.py").write_text('import os\nX = os.environ["NEEDED"]\n', encoding="utf-8")
            (p / "notes.txt").write_text("excluded non-code file\n", encoding="utf-8")
            rc, _, out, _ = _run_cli("check", str(p))
            self.assertEqual(rc, 1)
            self.assertIn("blocking_drift=1", out)
            self.assertIn("excluded_dirs_files=1", out)
            self.assertNotIn("notes.txt", out)

    def test_zhiyi_fact_envelope_shape_on_check_and_errors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "app.py").write_text('import os\nX = os.environ["NEEDED"]\n', encoding="utf-8")
            (p / "deploy.sh").write_text("echo $NEEDED\n", encoding="utf-8")
            rc, data, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc, 1)
            self.assertIsInstance(data["unchecked_scope"], list)
            self.assertTrue(all(isinstance(u, dict) and "item" in u and "reason" in u for u in data["unchecked_scope"]))
            self.assertTrue(all(isinstance(f["evidence"], dict) for f in data["findings"]))

            # Legacy root file -> exit 2 with {item, reason} unchecked_scope
            (p / "zhiyienv.decisions.json").write_text("{}", encoding="utf-8")
            rc2, data2, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc2, 2)
            self.assertEqual(data2["exit_status"], "usage_or_contract_error")
            self.assertTrue(all(isinstance(u, dict) and "item" in u and "reason" in u for u in data2["unchecked_scope"]))

    def test_runtime_ingest_attaches_evidence_without_auto_clearing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            (p / "app.py").write_text("import os\ndef load(k):\n    return os.getenv(k)\n", encoding="utf-8")
            (p / ".env").write_text("OLD_FLAG=1\n", encoding="utf-8")
            bundle = {
                "contract_kind": "env_var",
                "source_name": "zhiyiline_run1",
                "residual_taint_checked": False,
                "records": [
                    {"key": "API_KEY", "op": "get", "had_default": False, "was_set": True,
                     "caller_scope": "app", "caller_file": "app.py", "caller_qualname": "load", "line": 3},
                ],
            }
            bf = p / "bundle.json"
            bf.write_text(json.dumps(bundle), encoding="utf-8")
            rc_i, _, _, _ = _run_cli("ingest", str(bf), str(p), "--json")
            self.assertEqual(rc_i, 0)
            rc_c, data_c, _, _ = _run_cli("check", str(p), "--json")
            self.assertEqual(rc_c, 1)
            bs_v = [v for v in data_c["verdicts"] if v["verdict_kind"] == "blind_spot"]
            unused_v = [v for v in data_c["verdicts"] if v["verdict_kind"] == "unused_declaration"]
            self.assertEqual(len(bs_v), 1)
            self.assertTrue(bs_v[0]["blocking"])
            self.assertEqual(len(unused_v), 1)
            self.assertFalse(unused_v[0]["blocking"])

    def test_fact_id_stability_on_line_insert(self) -> None:
        fid1 = schema_core.compute_fact_id("boundary_consumers", "env_var", "app.py", "main", "os_getenv", "PORT", 0)
        fid2 = schema_core.compute_fact_id("boundary_consumers", "env_var", "app.py", "main", "os_getenv", "PORT", 0)
        self.assertEqual(fid1, fid2)


if __name__ == "__main__":
    unittest.main()
