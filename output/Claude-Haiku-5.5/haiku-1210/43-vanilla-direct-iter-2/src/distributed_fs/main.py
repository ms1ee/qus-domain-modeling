"""Entry point: python src/distributed_fs/main.py

Makes the package importable as 'distributed_fs' by placing src/ on sys.path
and removing this script's own directory from sys.path, so that package
modules are always imported through the absolute 'distributed_fs.<module>' path.
"""

import os
import sys


def _bootstrap():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.dirname(here)
    sys.path = [p for p in sys.path if os.path.abspath(p or os.curdir) != here]
    if src not in sys.path:
        sys.path.insert(0, src)


_bootstrap()

from distributed_fs.cli import main as run_cli  # noqa: E402


if __name__ == "__main__":
    sys.exit(run_cli())
