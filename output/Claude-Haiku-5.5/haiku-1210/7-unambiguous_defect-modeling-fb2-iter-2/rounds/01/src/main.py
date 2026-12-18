"""Program entry point for the command line board game battle system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.menu import Lobby  # noqa: E402
from utils.config import DEFAULT_DB_PATH  # noqa: E402


def main():
    lobby = Lobby(DEFAULT_DB_PATH)
    lobby.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
