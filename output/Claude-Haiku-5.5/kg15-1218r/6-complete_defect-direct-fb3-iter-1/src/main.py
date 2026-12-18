"""程序入口：python -m src.main 或 python src/main.py 均可启动。"""
import os
import sys

# 保证以脚本方式运行时也能以包的形式导入 src
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.cli import run  # noqa: E402


if __name__ == "__main__":
    run()
