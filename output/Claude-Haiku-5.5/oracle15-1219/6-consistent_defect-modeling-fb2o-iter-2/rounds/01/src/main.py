"""程序入口：启动交互式命令行界面。

运行方式（在项目根目录下）：python -m src.main
"""

from .menus import run_app
from .state import AppState


def main() -> None:
    print("欢迎使用命令行数据预处理与分析工具")
    state = AppState()
    try:
        run_app(state)
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
