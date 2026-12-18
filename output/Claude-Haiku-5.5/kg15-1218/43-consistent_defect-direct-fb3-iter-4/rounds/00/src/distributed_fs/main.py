"""Entry point: python src/distributed_fs/main.py

Running as a script puts the package directory on sys.path, which would let
package modules shadow standard-library names. The bootstrap below removes
that entry and inserts src/ instead, so "import distributed_fs.<module>" works.
"""

import os
import sys


def _bootstrap():
    package_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(package_dir)
    sys.path[:] = [
        p for p in sys.path
        if os.path.abspath(p or os.curdir) != package_dir
    ]
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


if __name__ == "__main__":
    _bootstrap()
    from distributed_fs.cli import main

    sys.exit(main())
