"""Entry point for the Library Management System.

Run with:  python src/main.py   (or cd src && python main.py)
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from cli.menus import run_app  # noqa: E402
from utils.database import db_manager  # noqa: E402
from utils.logger import log_error  # noqa: E402


def main():
    exit_code = 0
    try:
        run_app()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting safely.")
    except Exception as exc:  # last-resort guard: the program must not crash
        log_error("main", f"Unexpected error: {exc!r}")
        print("An unexpected error occurred. Details were written to logs/system.log.")
        exit_code = 1
    finally:
        db_manager.close_all()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
