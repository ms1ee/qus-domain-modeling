"""Entry point of the command line board game battle and statistics system."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lobby import GameLobby  # noqa: E402


def main():
    lobby = GameLobby()
    lobby.run()


if __name__ == "__main__":
    main()
