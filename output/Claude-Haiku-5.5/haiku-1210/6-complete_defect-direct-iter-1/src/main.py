"""Program entry point.

Run from the project root with:
    python -m src.main
"""
import sys

from .cli import run


def main():
    try:
        run()
    except KeyboardInterrupt:
        print("\n程序已中断。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
