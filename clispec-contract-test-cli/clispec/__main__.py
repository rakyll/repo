"""Module entrypoint for `python3 -m clispec`."""

from __future__ import annotations

import sys

from clispec.cli import main


if __name__ == "__main__":
    sys.exit(main())
