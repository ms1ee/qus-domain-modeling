"""Entry point for the command line board game battle and statistics system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app import GameApp  # noqa: E402


def main():
    app = GameApp()
    app.run()


if __name__ == "__main__":
    main()
