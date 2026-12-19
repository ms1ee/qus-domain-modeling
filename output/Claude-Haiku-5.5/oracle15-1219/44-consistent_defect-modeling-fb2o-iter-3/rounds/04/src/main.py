"""
Entry point: ``python src/main.py [options]``.

Adds the ``src`` directory to the import path so the modules can be imported
as top-level modules regardless of the current working directory.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
