"""Program entry point for the command line board game battle and statistics system."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.app import App  # noqa: E402


def main():
    App().run()


if __name__ == "__main__":
    main()
