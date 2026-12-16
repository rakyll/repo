"""Module entry point for `python3 -m httpspec_cli`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
