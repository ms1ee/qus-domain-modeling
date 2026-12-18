"""Program entry point. Run with: python src/main.py"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import BattleApp  # noqa: E402


def main():
    BattleApp().run()


if __name__ == "__main__":
    main()
