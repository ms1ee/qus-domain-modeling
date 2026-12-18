"""程序入口。

运行方式（在项目根目录执行）：
    python -m src.main
"""

from .cli import Cli


def main():
    Cli().run()


if __name__ == "__main__":
    main()
