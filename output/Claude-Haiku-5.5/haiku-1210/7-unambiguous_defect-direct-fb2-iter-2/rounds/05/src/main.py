"""Entry point for the Command Line Board Game Battle and Data Statistics System."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.menu import GameApplication  # noqa: E402


def main():
    app = GameApplication()
    app.run()


if __name__ == "__main__":
    main()
