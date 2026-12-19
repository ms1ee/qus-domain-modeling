"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the src/ directory is placed on sys.path so that
the package modules can be imported as ``distributed_fs.<module>``.
"""
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_SCRIPT_DIR)

# Remove the package directory from sys.path so that package module names
# (config.py, client.py, ...) never shadow other modules.
sys.path = [
    p for p in sys.path
    if os.path.abspath(p or os.getcwd()) != _SCRIPT_DIR
]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
