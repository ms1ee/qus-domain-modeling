"""程序入口。运行方式（在项目根目录下）：python -m src.main"""
from __future__ import annotations

import sys

from .cli import AppState, QuitApplication, main_loop


def main() -> int:
    print("欢迎使用数据预处理与分析命令行工具。")
    state = AppState()
    try:
        main_loop(state)
    except QuitApplication:
        pass
    except KeyboardInterrupt:
        print()
    print("感谢使用，再见！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
