"""Package marker for src/.

Importing the package makes the sibling modules importable by their
top-level names (``import globalvar``, ``from config import ...``). Modules
are not imported here, so an import error in one module cannot break the
import of the others.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
