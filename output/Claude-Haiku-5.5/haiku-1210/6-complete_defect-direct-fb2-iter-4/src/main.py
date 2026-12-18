"""程序入口：python -m src.main"""
import sys

from .cli import App


def main():
    try:
        App().run()
    except KeyboardInterrupt:
        print("\n程序已中断。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
