"""Entry point: python src/distributed_fs/main.py"""

import os
import sys


def _bootstrap_path():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.dirname(script_dir)
    cleaned = []
    for entry in sys.path:
        resolved = os.path.abspath(entry or os.curdir)
        if resolved != script_dir:
            cleaned.append(entry)
    sys.path[:] = cleaned
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


_bootstrap_path()

from distributed_fs.shell import Shell  # noqa: E402


def main():
    Shell().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
