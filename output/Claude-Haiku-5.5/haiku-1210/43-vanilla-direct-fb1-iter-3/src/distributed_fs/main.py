"""Entry point: run as `python src/distributed_fs/main.py`."""

import os
import sys

_SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
