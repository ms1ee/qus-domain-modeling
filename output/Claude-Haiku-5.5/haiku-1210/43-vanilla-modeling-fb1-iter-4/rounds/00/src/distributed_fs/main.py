"""Entry point: python src/distributed_fs/main.py

Works when run as a script (the package directory is then on sys.path[0])
and when the package is imported with src/ on sys.path.
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
