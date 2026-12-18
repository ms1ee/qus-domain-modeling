"""Entry point: run as `python src/distributed_fs/main.py`.

The script makes the parent directory (src/) importable so that the package
modules can use absolute imports such as `distributed_fs.cli`.
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
