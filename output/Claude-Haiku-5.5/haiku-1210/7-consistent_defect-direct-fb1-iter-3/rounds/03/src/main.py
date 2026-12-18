"""Entry point for the board game battle and data statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.lobby import GameLobby  # noqa: E402


def main():
    lobby = GameLobby()
    lobby.run()


if __name__ == "__main__":
    main()
