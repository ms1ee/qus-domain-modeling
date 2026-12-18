"""Entry point: python src/distributed_fs/main.py

Commands are read line by line from stdin until ``exit`` or end of input.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)


def _prepare_sys_path():
    """Make the ``distributed_fs`` package importable when run as a script.

    When this file is executed directly, Python puts ``src/distributed_fs`` on
    ``sys.path[0]``. That directory is removed so that module names are not
    shadowed, and ``src/`` is inserted instead.
    """
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
    if not any(os.path.abspath(p or os.curdir) == _SRC for p in sys.path):
        sys.path.insert(0, _SRC)


_prepare_sys_path()

from distributed_fs.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
