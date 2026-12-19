"""Entry point.

Run from the task root with:  python src/distributed_fs/main.py
"""
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_SCRIPT_DIR)

# Make the package importable as "distributed_fs" and avoid the package
# directory shadowing any standard library module names.
if _SCRIPT_DIR in sys.path:
    sys.path.remove(_SCRIPT_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.cli import ShellApp  # noqa: E402


def main():
    app = ShellApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
