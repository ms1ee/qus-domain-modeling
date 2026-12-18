"""Entry point. Run with: python src/distributed_fs/main.py"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# Running as a script puts the package directory on sys.path, where module
# names such as "config" or "logger" could shadow other modules. Remove it and
# put src/ in front so that "distributed_fs.<module>" imports resolve.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
