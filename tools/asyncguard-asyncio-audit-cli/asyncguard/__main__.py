"""Module entry point for `python -m asyncguard`."""

import sys

from asyncguard.cli import main

if __name__ == "__main__":
    sys.exit(main())
