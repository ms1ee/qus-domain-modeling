"""Package marker for the Beijing Subway fare calculation system.

The modules in this directory import their siblings by top-level name
(e.g. ``from models import Graph``). When the package is imported as
``src.<module>`` from another working directory, this file makes the
``src`` directory importable so those top-level imports keep working.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
