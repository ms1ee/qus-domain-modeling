"""Entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When run as a script, sys.path[0] is the package directory. Remove it so that
# package modules are only imported through the "distributed_fs" package name,
# and make sure src/ is importable.
sys.path[:] = [p for p in sys.path
               if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.shell import Shell  # noqa: E402


def main():
    shell = Shell()
    return shell.run()


if __name__ == "__main__":
    sys.exit(main())
