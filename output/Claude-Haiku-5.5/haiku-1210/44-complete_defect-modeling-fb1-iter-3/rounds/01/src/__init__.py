"""Beijing Subway fare calculation system.

The modules in this directory import each other by their plain names
(for example ``from models import Graph``). This package initializer adds the
package directory to ``sys.path`` so those imports also work when the package
is imported as ``src.<module>`` or executed with ``python -m src``.
"""

import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
if _PACKAGE_DIR not in sys.path:
    sys.path.insert(0, _PACKAGE_DIR)
