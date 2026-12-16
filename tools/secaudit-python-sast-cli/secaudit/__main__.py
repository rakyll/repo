"""Entry point for `python -m secaudit`."""

import sys

from secaudit.cli import main

if __name__ == "__main__":
    sys.exit(main())
