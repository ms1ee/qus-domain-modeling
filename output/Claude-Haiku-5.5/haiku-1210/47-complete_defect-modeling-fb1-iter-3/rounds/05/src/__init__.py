"""Library Management System package root.

Importing this package makes the modules under src/ (config, utils, models,
services, cli) importable by their top-level names, so both ``import utils.database``
and ``import src.utils.database`` resolve correctly.
"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
