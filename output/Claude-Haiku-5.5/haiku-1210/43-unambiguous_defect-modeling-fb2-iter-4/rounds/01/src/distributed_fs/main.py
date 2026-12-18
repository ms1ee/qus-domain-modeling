"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the src/ directory is put on sys.path so that the
package can be imported as ``distributed_fs``.
"""
import os
import sys


def _bootstrap():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    # Avoid shadowing standard modules with files of this package directory.
    while script_dir in sys.path:
        sys.path.remove(script_dir)
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


_bootstrap()

from distributed_fs.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
