"""Entry point for the command line board game battle and data statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.menus import ConsoleApp  # noqa: E402


def main():
    app = ConsoleApp()
    app.run()


if __name__ == "__main__":
    main()
