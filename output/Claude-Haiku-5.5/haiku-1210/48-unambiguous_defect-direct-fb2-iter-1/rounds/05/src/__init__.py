"""Maze problem package.

Ensures this directory is on sys.path so that the flat module imports used
throughout the project (for example ``from config import ...``) resolve
whether the modules are imported as ``src.<module>`` or as top-level modules.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
