"""Program entry point for the board game battle and statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lobby import Lobby  # noqa: E402


def main():
    Lobby().run()


if __name__ == "__main__":
    main()
