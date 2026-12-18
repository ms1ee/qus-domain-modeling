"""Entry point: python src/distributed_fs/main.py

Makes the parent directory (src/) importable so that the package can be
imported as ``distributed_fs`` whether this file is run as a script or not.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
