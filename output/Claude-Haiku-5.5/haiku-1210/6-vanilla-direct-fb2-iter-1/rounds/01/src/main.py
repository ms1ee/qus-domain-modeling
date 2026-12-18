"""程序入口。

在项目根目录执行：
    python -m src.main
"""
import pandas as pd

from .cli import run_app


def main() -> None:
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 60)
    pd.set_option("display.max_colwidth", 40)
    try:
        run_app()
    except KeyboardInterrupt:
        print("\n已中断，程序退出。")


if __name__ == "__main__":
    main()
