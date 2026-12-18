"""Package marker for src/.

Importing the package (for example ``import src.rider``) makes the directory
containing this file importable, so the sibling modules can import one
another by their top-level names (``import globalvar``, ``from config import
...``) in the same way as when the scripts are run directly.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
