"""Entry point: python src/distributed_fs/main.py

Works when run as a script: the package parent (src/) is put on sys.path and
the script's own directory is removed so modules are imported only through
the 'distributed_fs' package name.
"""

import os
import sys


def _bootstrap():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    if sys.path and os.path.abspath(sys.path[0]) == script_dir:
        sys.path.pop(0)
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


def main():
    _bootstrap()
    from distributed_fs.shell import Shell

    Shell().run()


if __name__ == "__main__":
    main()
