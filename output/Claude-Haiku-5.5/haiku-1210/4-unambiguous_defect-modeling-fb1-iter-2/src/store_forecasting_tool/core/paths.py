"""Filesystem locations used by the store forecasting tool."""
from __future__ import annotations

from pathlib import Path

# src/store_forecasting_tool/core/paths.py -> parents[3] is the task root
PACKAGE_DIR: Path = Path(__file__).resolve().parents[1]
SRC_DIR: Path = PACKAGE_DIR.parent
ROOT_DIR: Path = SRC_DIR.parent
DATA_DIR: Path = SRC_DIR / "data"
PROJECTS_DIR: Path = DATA_DIR / "projects"
TEMPLATE_CSV_PATH: Path = DATA_DIR / "template.csv"
EVALUATION_DIR: Path = ROOT_DIR / "evaluation"
