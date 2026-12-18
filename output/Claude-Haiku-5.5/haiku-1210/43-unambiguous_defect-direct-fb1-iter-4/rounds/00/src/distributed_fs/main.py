"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the src/ directory is put on sys.path so that
absolute imports of the ``distributed_fs`` package resolve.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.cli import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
