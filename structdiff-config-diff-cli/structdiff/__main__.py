"""Entry point for `python3 -m structdiff`."""

from __future__ import annotations

import sys

from structdiff.cli import main

if __name__ == "__main__":
    sys.exit(main())
