"""Program entry point for the command line board game system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app import App, DEFAULT_DB_PATH  # noqa: E402


def main():
    app = App(DEFAULT_DB_PATH)
    app.run()


if __name__ == "__main__":
    main()
