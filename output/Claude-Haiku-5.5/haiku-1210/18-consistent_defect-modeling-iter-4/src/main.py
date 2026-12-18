"""Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
