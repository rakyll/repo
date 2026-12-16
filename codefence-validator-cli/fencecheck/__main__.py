"""Module entry point for `python3 -m fencecheck`."""

from __future__ import annotations

import sys

from fencecheck.cli import main

if __name__ == "__main__":
    sys.exit(main())
