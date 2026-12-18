"""Command-line entry point.

Run from the project root with:
    python -m src.main --stores 10 --sales 100
"""

from __future__ import annotations

import argparse
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_display import_placeholder  # noqa: F401  (replaced below)
