import json
import os
import shutil
import tempfile
import unittest

import cli


class ZhiyienvE2ETest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="zhiyienv_ci_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, rel, text):
        full = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_polyglot_check_decide_scan_clear(self):
        self._write(
            "app.py",
            "import os\n"
            "from pydantic_settings import BaseSettings, SettingsConfigDict\n"
            "class Settings(BaseSettings):\n"
            "    model_config = SettingsConfigDict(env_prefix='APP_')\n"
            "    db_url: str\n"
            "    debug: bool = False\n"
            "os.environ['RUNTIME_WRITTEN'] = '1'\n"
            "secret = os.environ['MISSING_REQ']\n"
            "dyn = os.getenv(dynamic_key)\n",
        )
        self._write(
            "web.ts",
            "const api = import.meta.env.VITE_API_URL || 'http://localhost';\n"
            "const opt = process.env.OPT_FLAG ?? 'off';\n",
        )
        self._write(
            "main.rs",
            "fn main() { let _ = std::env::var(\"RUST_TOKEN\").unwrap(); }\n",
        )
        self._write(
            ".env.example",
            "APP_DB_URL=postgres://localhost/db\n"
            "APP_DEBUG=false\n"
            "VITE_API_URL=http://localhost\n"
            "OPT_FLAG=on\n"
            "RUST_TOKEN=dev\n",
        )
        self._write(
            "compose.yml",
            "services:\n"
            "  db:\n"
            "    image: postgres:15\n"
            "    environment:\n"
            "      - POSTGRES_PASSWORD=${DB_PASS}\n"
            "  web:\n"
            "    build: .\n"
            "    environment:\n"
            "      - APP_DB_URL=postgres://localhost/db\n",
        )
        self._write(
            ".github/workflows/ci.yml",
            "steps:\n  - env:\n      TOKEN: ${{ secrets.DEPLOY_TOKEN }}\n",
        )
        self._write("deploy.sh", "#!/bin/sh\necho $SECRET\n")

        res = cli.run_cli(["check", self.tmp, "--json"])
        self.assertEqual(res["exit_code"], 1)
        rep = json.loads(res["stdout"])
        by_fid = {v["finding_id"]: v["verdict"] for v in rep["verdicts"]}

        self.assertEqual(by_fid["app_runtime::APP_DB_URL"], "aligned")
        self.assertEqual(by_fid["app_runtime::RUST_TOKEN"], "aligned")
        self.assertEqual(by_fid["frontend_build::VITE_API_URL"], "aligned")
        self.assertEqual(by_fid["app_runtime::MISSING_REQ"], "missing_declaration")
        self.assertEqual(by_fid["app_runtime::APP_DEBUG"], "default_conflict")
        self.assertEqual(by_fid["app_runtime::OPT_FLAG"], "default_conflict")
        self.assertNotIn("app_runtime::RUNTIME_WRITTEN", by_fid)
        self.assertEqual(by_fid["ci::DEPLOY_TOKEN"], "aligned")
        self.assertEqual(by_fid["third_party_service::POSTGRES_PASSWORD"], "aligned")
        self.assertEqual(rep["third_party_consumed"], ["DB_PASS"])
        self.assertEqual(len(rep["coverage"]["unsupported"]), 1)
        self.assertEqual(rep["coverage"]["unsupported"][0]["path"], "deploy.sh")
        self.assertEqual(rep["coverage"]["unsupported"][0]["rule"], "unsupported_shell")
        self.assertEqual(len(rep["coverage"]["unsupported"][0]["fingerprint"]), 12)

        # decide & clear
        d_res = cli.run_cli(
            [
                "decide",
                self.tmp,
                "app_runtime::MISSING_REQ",
                "--status",
                "accepted",
                "--reason",
                "injected by k8s",
            ]
        )
        self.assertEqual(d_res["exit_code"], 0)
        rep2 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep2["summary"]["decided"], 1)

        c_res = cli.run_cli(["clear", self.tmp, "app_runtime::MISSING_REQ"])
        self.assertEqual(c_res["exit_code"], 0)
        rep3 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep3["summary"]["decided"], 0)

        # scan baseline & diff
        s_res = cli.run_cli(["scan", self.tmp])
        self.assertEqual(s_res["exit_code"], 0)
        rep4 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep4["baseline_diff"]["added"], [])
        self.assertEqual(rep4["baseline_diff"]["removed"], [])

    def test_stale_decision_is_counted(self):
        self._write("app.py", "import os\nx = os.environ['ONLY_READ']\n")
        res = cli.run_cli(["decide", self.tmp, "app_runtime::ONLY_READ",
                           "--status", "accepted", "--reason", "injected"])
        self.assertEqual(res["exit_code"], 0)
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep["exit_code"], 0)
        self.assertEqual(rep["summary"]["decided"], 1)
        self.assertEqual(rep["summary"]["stale_decisions"], 0)

        # Changing the evidence invalidates the decision.
        self._write("app.py", "import os\nx = os.environ['ONLY_READ']  # moved\n")
        rep2 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep2["exit_code"], 1)
        self.assertEqual(rep2["summary"]["decided"], 1)
        self.assertEqual(rep2["summary"]["stale_decisions"], 1)
        self.assertEqual(rep2["stale_decisions"], 1)

    def test_python_imports_setdefault_in_and_unresolved_fallback(self):
        self._write(
            "app.py",
            "from os import getenv, environ\n"
            "import os as o\n"
            "a = getenv('FROM_GETENV')\n"
            "b = environ['FROM_ENVIRON']\n"
            "c = o.getenv('ALIASED_OS')\n"
            "d = o.environ.setdefault('SET_DEF', '1')\n"
            "e = 'IN_ENV' in o.environ\n",
        )
        self._write(".env", "SET_DEF=1\nIN_ENV=1\n")
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v = {(x["boundary"], x["var"]): x["verdict"] for x in rep["verdicts"]}
        self.assertEqual(rep["exit_code"], 1)
        self.assertEqual(v[("app_runtime", "FROM_GETENV")], "missing_declaration")
        self.assertEqual(v[("app_runtime", "FROM_ENVIRON")], "missing_declaration")
        self.assertEqual(v[("app_runtime", "ALIASED_OS")], "missing_declaration")
        self.assertEqual(v[("app_runtime", "SET_DEF")], "aligned")
        self.assertEqual(v[("app_runtime", "IN_ENV")], "aligned")

    def test_os_builtin_pydantic_alias_and_unused_isolation(self):
        self._write(
            "app.py",
            "import os\n"
            "from pydantic import Field\n"
            "from pydantic_settings import BaseSettings, SettingsConfigDict\n"
            "p = os.environ['PATH']\n"
            "class S(BaseSettings):\n"
            "    model_config = SettingsConfigDict(env_prefix='SVC_')\n"
            "    token: str = Field(alias='RAW_TOKEN')\n",
        )
        self._write(".env", "RAW_TOKEN=t\nORPHAN=1\n")
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v = {(x["boundary"], x["var"]): x["verdict"] for x in rep["verdicts"]}
        self.assertEqual(v[("os_builtin", "PATH")], "aligned")
        self.assertEqual(v[("app_runtime", "RAW_TOKEN")], "aligned")
        self.assertNotIn(("app_runtime", "SVC_TOKEN"), v)
        self.assertEqual(v[("app_runtime", "ORPHAN")], "unused_declaration")

    def test_dockerfile_arg_ci_env_config_conflict_and_inventory(self):
        self._write("app.py", "import os\nm = os.environ['APP_MODE']\n")
        self._write(".env", "APP_MODE=dev\nNEXT_PUBLIC_SECRET_KEY=k\n")
        self._write("web/main.ts", "const k = process.env.NEXT_PUBLIC_SECRET_KEY;\n")
        self._write("Dockerfile", "FROM python\nARG BUILD_X\nRUN echo $BUILD_X\nENV APP_MODE=prod\n")
        self._write(
            ".github/workflows/ci.yml",
            "on: push\njobs:\n  t:\n    env:\n      CI_ONLY: 1\n    steps:\n      - run: pytest\n        env:\n          STEP_VAR: ${{ secrets.STEP_VAR }}\n",
        )
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v = {(x["boundary"], x["var"]): x["verdict"] for x in rep["verdicts"]}
        self.assertEqual(v[("container_build", "BUILD_X")], "aligned")
        self.assertEqual(v[("ci", "CI_ONLY")], "aligned")
        self.assertEqual(v[("ci", "STEP_VAR")], "aligned")
        self.assertEqual(v[("app_runtime", "APP_MODE")], "default_conflict")
        self.assertEqual(v[("frontend_build", "NEXT_PUBLIC_SECRET_KEY")], "boundary_mismatch")

        inv = cli.run_cli(["inventory", self.tmp, "--json"])
        self.assertEqual(inv["exit_code"], 0)

    def test_os_builtin_decls_ci_secrets_and_undecided_exit_gate(self):
        # 1. os_builtin declared only (e.g. Dockerfile ENV UV_COMPILE_BYTECODE=1) -> aligned
        self._write("Dockerfile", "FROM python\nENV UV_COMPILE_BYTECODE=1\n")
        self._write(
            ".github/workflows/publish.yml",
            "on: release\njobs:\n  p:\n    steps:\n      - uses: pypa/gh-action-pypi-publish@v1\n        with:\n          password: ${{ secrets.PYPI_TOKEN }}\n",
        )
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v = {(x["boundary"], x["var"]): x["verdict"] for x in rep["verdicts"]}
        self.assertEqual(v[("os_builtin", "UV_COMPILE_BYTECODE")], "aligned")
        self.assertEqual(v[("ci", "PYPI_TOKEN")], "aligned")
        self.assertEqual(rep["exit_code"], 0)

        # 2. Dynamic read alone (no .env, verdicts empty) MUST still fail with exit_code == 1
        self._write("dyn.py", "import os\nk = 'X'\nv = os.getenv(k)\n")
        rep2 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertGreater(rep2["coverage"]["undecided_count"], 0)
        self.assertEqual(rep2["exit_code"], 1)

    def test_baseline_diff_and_inventory_group_by_boundary(self):
        self._write("app.py", "import os\na = os.environ['OLD_VAR']\n")
        self._write(".env", "OLD_VAR=1\n")
        self.assertEqual(cli.run_cli(["scan", self.tmp])["exit_code"], 0)

        self._write("app.py", "import os\na = os.environ['OLD_VAR']\nb = os.environ['NEW_VAR']\n")
        rep = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(
            rep["baseline_diff"]["added"],
            [{"boundary": "app_runtime", "var": "NEW_VAR"}],
        )
        self.assertEqual(rep["baseline_diff"]["removed"], [])

        inv = json.loads(cli.run_cli(["inventory", self.tmp, "--json"])["stdout"])
        self.assertEqual(inv["vars"].get("app_runtime"), ["NEW_VAR", "OLD_VAR"])

    def test_zhiyienv_package_namespace_wrapper(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        import zhiyienv

        self._write("app.py", "import os\nx = os.environ['PKG_VAR']\n")
        self._write(".env", "PKG_VAR=1\n")
        res = zhiyienv.run_cli(["check", self.tmp, "--json"])
        self.assertEqual(res["exit_code"], 0)
        rep = json.loads(res["stdout"])
        self.assertEqual(rep["summary"]["aligned"], 1)

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(zhiyienv.main(["--help"]), 0)
        self.assertIn("Usage:", out.getvalue())

        out_v = io.StringIO()
        with redirect_stdout(out_v):
            self.assertEqual(zhiyienv.main(["--version"]), 0)
        self.assertEqual(out_v.getvalue().strip(), f"zhiyienv {zhiyienv.__version__}")

        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(zhiyienv.main([]), 2)
        self.assertIn("Usage:", err.getvalue())

    def test_compose_passthrough_third_party_undecided_list_and_mode(self):
        self._write(
            "compose.yml",
            "services:\n"
            "  db:\n"
            "    image: postgres:16\n"
            "    environment:\n"
            "      - POSTGRES_PASSWORD=secret\n"
            "  web:\n"
            "    build: .\n"
            "    environment:\n"
            "      - REDIS_URL\n",
        )
        self._write(
            "app.py",
            "import os\n"
            "r = os.environ['REDIS_URL']\n"
            "opt = os.getenv('OPT_TIMEOUT', '30')\n"
            "req = os.environ['REQ_SECRET']\n"
            "k = 'DYN'\n"
            "d = os.getenv(k)\n",
        )
        # Default service mode: OPT_TIMEOUT is missing_declaration, POSTGRES_PASSWORD is aligned, REDIS_URL is aligned
        res_srv = cli.run_cli(["check", self.tmp, "--json"])
        self.assertEqual(res_srv["exit_code"], 1)
        rep_srv = json.loads(res_srv["stdout"])
        v_srv = {(x["boundary"], x["var"]): x["verdict"] for x in rep_srv["verdicts"]}
        self.assertEqual(rep_srv["mode"], "service")
        self.assertEqual(v_srv[("app_runtime", "REDIS_URL")], "aligned")
        self.assertEqual(v_srv[("third_party_service", "POSTGRES_PASSWORD")], "aligned")
        self.assertEqual(v_srv[("app_runtime", "OPT_TIMEOUT")], "missing_declaration")
        self.assertEqual(v_srv[("app_runtime", "REQ_SECRET")], "missing_declaration")
        self.assertEqual(len(rep_srv["undecided"]), 1)
        self.assertEqual(rep_srv["undecided"][0]["file"], "app.py")

        # Text output includes file:line, (required)/(optional), unified blind_spot ID, and exit-1 cause
        txt = cli.run_cli(["check", self.tmp])["stdout"]
        self.assertIn("app.py:4", txt)
        self.assertIn("(required)", txt)
        self.assertIn("(optional)", txt)
        self.assertIn("[undecided] blind_spot::app.py::dynamic_os.getenv#1 app.py:6", txt)
        self.assertIn("exit 1 caused by: 2 drift, 1 undecided", txt)

        # CLI mode: OPT_TIMEOUT becomes aligned, REQ_SECRET stays missing_declaration
        res_cli = cli.run_cli(["check", self.tmp, "--mode", "cli", "--json"])
        rep_cli = json.loads(res_cli["stdout"])
        v_cli = {(x["boundary"], x["var"]): x["verdict"] for x in rep_cli["verdicts"]}
        self.assertEqual(rep_cli["mode"], "cli")
        self.assertEqual(v_cli[("app_runtime", "OPT_TIMEOUT")], "aligned")
        self.assertEqual(v_cli[("app_runtime", "REQ_SECRET")], "missing_declaration")

        # zhiyienv.toml mode = "library"
        self._write("zhiyienv.toml", '[zhiyienv]\nmode = "library"\n')
        rep_lib = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v_lib = {(x["boundary"], x["var"]): x["verdict"] for x in rep_lib["verdicts"]}
        self.assertEqual(rep_lib["mode"], "library")
        self.assertEqual(v_lib[("app_runtime", "OPT_TIMEOUT")], "aligned")
        self.assertEqual(v_lib[("app_runtime", "REQ_SECRET")], "missing_declaration")

    def test_indirect_env_refs_getattr_and_unsupported_shell_fail_closed(self):
        # 1. Python local alias: env = os.environ; env["APP_TOKEN"] -> missing_declaration
        self._write("a.py", "import os\nenv = os.environ\ntok = env['APP_TOKEN']\n")
        rep1 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        v1 = {(x["boundary"], x["var"]): x["verdict"] for x in rep1["verdicts"]}
        self.assertEqual(rep1["exit_code"], 1)
        self.assertEqual(v1[("app_runtime", "APP_TOKEN")], "missing_declaration")

        # 2. Python getattr(os, "getenv") -> undecided; getattr(os, "O_BINARY", 0) -> clean
        shutil.rmtree(self.tmp)
        self.tmp = tempfile.mkdtemp(prefix="zhiyienv_ci_")
        self._write("b.py", "import os\nx = getattr(os, 'O_BINARY', 0)\n")
        rep_clean = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep_clean["exit_code"], 0)
        self._write("b.py", "import os\nx = getattr(os, 'getenv')('APP_TOKEN')\n")
        rep_ga = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep_ga["exit_code"], 1)
        self.assertGreaterEqual(len(rep_ga["undecided"]), 1)

        # 3. JS indirect alias const env = process.env -> undecided; spread { ...process.env } -> clean
        shutil.rmtree(self.tmp)
        self.tmp = tempfile.mkdtemp(prefix="zhiyienv_ci_")
        self._write("s.js", "const e = { ...process.env, CHILD: '1' };\n")
        rep_sp = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep_sp["exit_code"], 0)
        self._write("s.js", "const env = process.env;\nconsole.log(env.APP_TOKEN);\n")
        rep_js = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep_js["exit_code"], 1)
        self.assertEqual(rep_js["undecided"][0]["kind"], "indirect_js_env")

        # 4. Unsupported shell script alone must fail closed (exit 1)
        shutil.rmtree(self.tmp)
        self.tmp = tempfile.mkdtemp(prefix="zhiyienv_ci_")
        self._write("deploy.sh", '#!/bin/sh\necho "$APP_TOKEN"\n')
        rep_sh = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep_sh["coverage"]["unsupported_count"], 1)
        self.assertEqual(rep_sh["exit_code"], 1)

    def test_v023_debug_port_not_builtin_decision_stability_and_cli_hint(self):
        self._write(
            "app.py",
            "import os\n"
            "db = os.environ['DATABASE_URL']\n"
            "port = os.getenv('PORT', '8000')\n"
            "debug = os.getenv('DEBUG', 'false')\n"
            "def dyn(k): return os.environ[k]\n",
        )
        self._write(".env", "DATABASE_URL=postgres://localhost/app\nREDIS_URL=redis://localhost:6379\nUNUSED_OLD_VAR=1\n")
        res1 = cli.run_cli(["check", self.tmp, "--json"])
        rep1 = json.loads(res1["stdout"])
        v1 = {(x["boundary"], x["var"]): x["verdict"] for x in rep1["verdicts"]}
        self.assertEqual(v1[("app_runtime", "DEBUG")], "missing_declaration")
        self.assertEqual(v1[("app_runtime", "PORT")], "missing_declaration")
        self.assertEqual(v1[("app_runtime", "REDIS_URL")], "undecided")
        self.assertEqual(v1[("app_runtime", "UNUSED_OLD_VAR")], "undecided")

        txt1 = cli.run_cli(["check", self.tmp])["stdout"]
        self.assertIn("(mode=service, exit 1)", txt1)
        self.assertIn("declared with no read in scanned files; marked undecided due to dynamic/unresolved reader in boundary", txt1)
        self.assertIn("hint: 2 optional read(s)", txt1)

        # Decide REDIS_URL as accepted, then fix the unrelated dynamic reader
        dec = cli.run_cli(["decide", self.tmp, "app_runtime::REDIS_URL", "--status", "accepted", "--reason", "used by worker"])
        self.assertEqual(dec["exit_code"], 0)
        self._write(
            "app.py",
            "import os\n"
            "db = os.environ['DATABASE_URL']\n"
            "port = os.getenv('PORT', '8000')\n"
            "debug = os.getenv('DEBUG', 'false')\n",
        )
        rep2 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep2["summary"]["stale_decisions"], 0)
        txt2 = cli.run_cli(["check", self.tmp])["stdout"]
        self.assertIn("[decided:accepted/active]", txt2)

    def test_v030_unified_blind_spot_decide_line_shift_and_stale(self):
        self._write("app.py", "import os\ndef f(k):\n    return os.environ[k]\n")
        self._write("deploy.sh", "#!/bin/sh\necho ok\n")
        rep1 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep1["exit_code"], 1)
        self.assertEqual(rep1["summary"]["undecided"], 2)
        fids = sorted(v["finding_id"] for v in rep1["verdicts"] if v["boundary"] == "blind_spot")
        self.assertEqual(fids, ["blind_spot::app.py::dynamic_os_environ_read#1", "blind_spot::deploy.sh"])

        # Decide both blind spots -> exit 0 and undecided=0
        for fid in fids:
            r = cli.run_cli(["decide", self.tmp, fid, "--status", "accepted", "--reason", "reviewed"])
            self.assertEqual(r["exit_code"], 0)
        rep2 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep2["exit_code"], 0)
        self.assertEqual(rep2["summary"]["undecided"], 0)
        self.assertEqual(rep2["summary"]["decided"], 2)
        self.assertEqual(rep2["summary"]["stale_decisions"], 0)

        # Insert 3 comment lines at top of app.py -> line shift must NOT invalidate decision
        self._write("app.py", "# c1\n# c2\n# c3\nimport os\ndef f(k):\n    return os.environ[k]\n")
        rep3 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep3["exit_code"], 0)
        self.assertEqual(rep3["summary"]["stale_decisions"], 0)

        # Edit deploy.sh content -> only deploy.sh becomes stale and flips exit_code back to 1
        self._write("deploy.sh", "#!/bin/sh\necho changed\n")
        rep4 = json.loads(cli.run_cli(["check", self.tmp, "--json"])["stdout"])
        self.assertEqual(rep4["exit_code"], 1)
        self.assertEqual(rep4["summary"]["undecided"], 1)
        self.assertEqual(rep4["summary"]["stale_decisions"], 1)


if __name__ == "__main__":
    unittest.main()
