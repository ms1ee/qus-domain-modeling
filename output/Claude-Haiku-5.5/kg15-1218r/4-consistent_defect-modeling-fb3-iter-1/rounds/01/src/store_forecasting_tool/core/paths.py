"""Filesystem locations used by the program.

The task root is the parent directory of ``src/``. This module lives at
``<root>/src/store_forecasting_tool/core/paths.py``, so the root is four
levels above this file.
"""
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
SRC_DIR = ROOT_DIR / "src"
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = ROOT_DIR / "evaluation"
