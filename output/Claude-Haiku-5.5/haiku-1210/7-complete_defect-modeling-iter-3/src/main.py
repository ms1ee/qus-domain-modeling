"""Entry point: run with `python src/main.py`."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from ui.menu import MainMenu  # noqa: E402


def main():
    data_dir = os.path.join(PROJECT_ROOT, "data")
    menu = MainMenu(
        db_path=os.path.join(data_dir, "battle.db"),
        config_path=os.path.join(data_dir, "config.json"),
        export_dir=os.path.join(data_dir, "exports"),
    )
    menu.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
