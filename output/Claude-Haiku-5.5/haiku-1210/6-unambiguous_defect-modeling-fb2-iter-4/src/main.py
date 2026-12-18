"""程序入口：在项目根目录执行 python src/main.py 启动命令行工具。"""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cli import main  # noqa: E402

if __name__ == "__main__":
    main()
