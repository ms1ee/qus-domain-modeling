"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the src/ directory is put on sys.path so that the
package modules can import each other with absolute "distributed_fs.*" imports.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
