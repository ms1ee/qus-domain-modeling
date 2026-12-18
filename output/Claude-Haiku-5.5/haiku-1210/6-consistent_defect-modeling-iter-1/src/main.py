"""Program entry point for the command-line data preprocessing and analysis tool."""

import sys

from cli import Application


def main() -> int:
    try:
        Application().run()
    except KeyboardInterrupt:
        print("\n程序已中断。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
