import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import BattleApp  # noqa: E402


def main():
    app = BattleApp()
    app.run()


if __name__ == "__main__":
    main()
