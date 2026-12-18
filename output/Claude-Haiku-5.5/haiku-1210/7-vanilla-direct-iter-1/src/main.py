"""Entry point for the Command Line Board Game Battle and Data Statistics System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app.lobby import Lobby  # noqa: E402


def main():
    lobby = Lobby()
    try:
        lobby.run()
    finally:
        lobby.close()


if __name__ == "__main__":
    main()
