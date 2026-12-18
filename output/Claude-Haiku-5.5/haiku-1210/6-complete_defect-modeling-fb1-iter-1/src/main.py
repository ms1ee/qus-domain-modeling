"""Program entry point.

Run from the project root with either:
    python -m src.main
    python src/main.py
"""

import os
import sys

# Make the project root importable when the file is executed directly.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.cli import run_app  # noqa: E402


def main():
    try:
        run_app()
    except KeyboardInterrupt:
        print("\n操作已取消，程序退出。")
    except SystemExit as exc:
        if exc.code:
            print(exc.code)


if __name__ == "__main__":
    main()
