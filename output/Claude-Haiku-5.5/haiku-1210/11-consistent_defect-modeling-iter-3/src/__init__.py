"""Localized data processing and automated testing platform.

Importing this package makes the ``src`` directory and the project root
importable, so that ``utils`` can be imported as a top-level module and
``src.*`` modules can be imported from the project root.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SRC_DIR)

for _path in (_ROOT_DIR, _SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

__version__ = "1.0.0"
