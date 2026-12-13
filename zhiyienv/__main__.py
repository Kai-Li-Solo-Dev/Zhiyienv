"""Allow `python -m zhiyienv ...` execution."""

from __future__ import annotations

import sys

from zhiyienv import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
