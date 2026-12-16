"""Entrypoint for `python3 -m patchsplit`."""

import sys

from patchsplit.cli import main

if __name__ == "__main__":
    sys.exit(main())
