"""Run all Zhiyi unit test cases (`units/*/cases_*.json`) under unittest."""

from __future__ import annotations

import contextlib
import dataclasses
import enum
import glob
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _norm(value):
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _norm(dataclasses.asdict(value))
    if isinstance(value, enum.Enum):
        return _norm(value.value)
    if isinstance(value, dict):
        return {str(k): _norm(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    return value


class ZhiyiUnitCasesTest(unittest.TestCase):
    def test_all_unit_cases_pass(self):
        root_str = str(REPO_ROOT)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)

        case_files = sorted(glob.glob(str(REPO_ROOT / "units" / "*" / "cases_*.json")))
        self.assertGreater(len(case_files), 0, "no units/*/cases_*.json found")

        total = 0
        for case_file in case_files:
            unit_name = Path(case_file).parent.name
            with open(case_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            fn_name = data["函式"]
            fn = getattr(importlib.import_module(unit_name), fn_name)

            for case in data["題"]:
                total += 1
                want = case["預期"]
                args = case.get("參數", [])
                exp_exc = isinstance(want, dict) and "丟出" in want and set(want) <= {"丟出", "訊息"}
                case_label = f"{unit_name}.{fn_name}::{case['名字']}"

                with self.subTest(case=case_label):
                    cwd0 = os.getcwd()
                    with tempfile.TemporaryDirectory(prefix="zhiyienv_case_") as tmpdir:
                        try:
                            os.chdir(tmpdir)
                            for rel_fp, txt in (case.get("先有的檔") or {}).items():
                                parent = os.path.dirname(rel_fp)
                                if parent:
                                    os.makedirs(parent, exist_ok=True)
                                with open(rel_fp, "w", encoding="utf-8") as out:
                                    out.write(txt)

                            buf_out, buf_err = io.StringIO(), io.StringIO()
                            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                                if exp_exc:
                                    with self.assertRaises(Exception) as ctx:
                                        fn(*args) if isinstance(args, list) else fn(**args)
                                    self.assertEqual(type(ctx.exception).__name__, want["丟出"])
                                    if want.get("訊息"):
                                        self.assertIn(want["訊息"], str(ctx.exception))
                                else:
                                    got = fn(*args) if isinstance(args, list) else fn(**args)
                                    self.assertEqual(_norm(got), want)
                        finally:
                            os.chdir(cwd0)

        self.assertGreaterEqual(total, 1500)


if __name__ == "__main__":
    unittest.main()
