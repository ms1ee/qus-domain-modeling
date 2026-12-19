"""程序入口。运行方式：python src/main.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run  # noqa: E402


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("\n程序已中断。")
</replace>
