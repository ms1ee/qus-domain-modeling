"""Entry point: python src/distributed_fs/main.py

Works when run as a script (from any working directory) and when imported as
distributed_fs.main with src/ on sys.path.
"""
import os
import sys


def _bootstrap_path():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    if sys.path and os.path.abspath(sys.path[0]) == script_dir:
        # Replace the package directory with src/ so absolute package imports work
        # and modules inside the package do not shadow standard library names.
        sys.path[0] = src_dir
    elif src_dir not in sys.path:
        sys.path.insert(0, src_dir)


_bootstrap_path()

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
