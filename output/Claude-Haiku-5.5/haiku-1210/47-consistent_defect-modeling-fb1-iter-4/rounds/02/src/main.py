"""Entry point for the Library Management System.

Run from the project root with:  python src/main.py
or from the src directory with:  python main.py
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config.database_mode import db_mode_manager  # noqa: E402
from ui.app import run_app  # noqa: E402


def main():
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    run_app()


if __name__ == "__main__":
    main()
