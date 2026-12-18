"""程序入口：启动交互式命令行数据预处理与分析工具。"""

import os
import sys

# 保证 src/ 目录在模块搜索路径中，使各模块可以直接按顶层模块名导入
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app_state import AppState  # noqa: E402
from menus import run_app  # noqa: E402


def main():
    state = AppState()
    run_app(state)


if __name__ == "__main__":
    main()
