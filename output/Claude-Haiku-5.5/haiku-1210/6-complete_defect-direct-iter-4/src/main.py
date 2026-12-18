"""Program entry point for the command-line data preprocessing and analysis tool."""
from __future__ import annotations

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli import CommandLineApp  # noqa: E402


def main() -> int:
    app = CommandLineApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
