"""Module entrypoint for `python3 -m termchart`."""

import sys

from termchart.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
