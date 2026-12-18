"""Entry point: python src/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.lobby import Lobby  # noqa: E402


def main():
    try:
        Lobby().run()
    except SystemExit as exc:
        if exc.code not in (None, 0):
            print(exc.code)


if __name__ == "__main__":
    main()
