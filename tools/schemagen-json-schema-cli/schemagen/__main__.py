"""Entry point for `python3 -m schemagen`."""

from __future__ import annotations

import sys

from schemagen.cli import main

if __name__ == "__main__":
    sys.exit(main())
