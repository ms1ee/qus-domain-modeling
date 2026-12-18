"""Food delivery dispatch simulator package.

The modules in this directory import one another by their bare names (for
example ``import globalvar``). Importing this package makes that directory
importable so the same modules work both when ``src/`` is on ``sys.path``
(top-level imports) and when the package is imported as ``src``.
"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
if _PACKAGE_DIR not in sys.path:
    sys.path.insert(0, _PACKAGE_DIR)
