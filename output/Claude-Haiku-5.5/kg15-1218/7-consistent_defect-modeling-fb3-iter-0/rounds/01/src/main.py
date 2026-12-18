"""Entry point for the command line board game battle and statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import LobbyApp  # noqa: E402


def main():
    app = LobbyApp()
    app.run()


if __name__ == "__main__":
    main()
