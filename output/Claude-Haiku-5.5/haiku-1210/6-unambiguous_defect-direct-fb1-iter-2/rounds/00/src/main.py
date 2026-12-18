"""程序入口：启动命令行数据预处理与分析工具。"""

import os
import sys

# 保证无论以 `python src/main.py` 还是 `python -m src.main` 方式运行，
# 同目录下的模块都能被直接导入。
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

from cli import main  # noqa: E402


if __name__ == "__main__":
    main()
