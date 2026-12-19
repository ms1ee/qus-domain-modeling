"""Entry point for the command-line board game battle and statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.app import GameApp  # noqa: E402


def main():
    app = GameApp()
    app.run()


if __name__ == "__main__":
    main()
