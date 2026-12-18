"""程序入口。

推荐在项目根目录执行：python -m src.main
直接执行 python src/main.py 时也可以正常启动。
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.app import main
else:
    from .app import main


if __name__ == "__main__":
    main()
