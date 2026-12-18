"""Package marker for src/.

Importing the package (for example ``import src.rider``) makes the sibling
modules importable by their top-level names and guarantees that each module
exists only once. The top-level module object is also registered under its
``src.<name>`` alias, so ``src.globalvar`` and ``globalvar`` refer to the same
object and share the same global state.
"""

import importlib
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

_MODULE_NAMES = (
    "globalvar",
    "config",
    "path_planner",
    "order_model",
    "rider",
    "order",
    "system",
    "display",
    "input_manager",
)

for _name in _MODULE_NAMES:
    try:
        _module = importlib.import_module(_name)
    except ImportError:
        continue
    sys.modules.setdefault(f"{__name__}.{_name}", _module)
