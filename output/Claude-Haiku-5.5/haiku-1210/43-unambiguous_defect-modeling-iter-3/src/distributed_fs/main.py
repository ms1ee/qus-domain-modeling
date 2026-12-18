"""Entry point: python src/distributed_fs/main.py

The script makes the directory that contains the ``distributed_fs`` package
(``src/``) importable so that absolute imports such as
``from distributed_fs.proxy import Proxy`` work when run as a script.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import run_shell  # noqa: E402


if __name__ == "__main__":
    sys.exit(run_shell())
