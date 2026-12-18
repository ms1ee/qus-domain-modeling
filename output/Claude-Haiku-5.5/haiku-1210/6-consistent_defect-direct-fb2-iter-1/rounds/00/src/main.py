"""程序入口。在项目根目录执行：python -m src.main"""

import os
import sys

# 保证无论以何种方式启动，都能正确导入 src 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
