"""Entry point: python src/distributed_fs/main.py

Works as a script from any working directory. It makes the directory that
contains the ``distributed_fs`` package importable and then starts the CLI.
"""

import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_SCRIPT_DIR)

# Avoid the package directory shadowing standard library module names.
if sys.path and os.path.abspath(sys.path[0]) == _SCRIPT_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
