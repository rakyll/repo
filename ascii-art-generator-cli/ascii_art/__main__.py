"""Allow running the CLI via `python3 -m ascii_art`."""

import sys

from ascii_art.cli import main

if __name__ == "__main__":
    sys.exit(main())
