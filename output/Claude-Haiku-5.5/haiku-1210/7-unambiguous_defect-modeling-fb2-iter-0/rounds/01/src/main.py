"""Application entry point for the command line board game system."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app.system import GameSystem  # noqa: E402


def main():
    db_path = os.path.join(os.getcwd(), "battle_data.db")
    system = GameSystem(db_path=db_path)
    system.run()


if __name__ == "__main__":
    main()
