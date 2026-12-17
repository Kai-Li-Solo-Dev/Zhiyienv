"""Module entrypoint for `python -m zhiyienv`."""

import sys

from zhiyienv.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
