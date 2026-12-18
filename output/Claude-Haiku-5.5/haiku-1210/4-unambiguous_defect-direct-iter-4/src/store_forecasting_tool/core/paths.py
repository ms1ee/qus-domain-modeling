"""Filesystem locations used by the forecasting tool."""

from pathlib import Path

# .../<task root>/src/store_forecasting_tool/core/paths.py
SRC_DIR = Path(__file__).resolve().parents[2]          # <task root>/src
PROJECT_ROOT = Path(__file__).resolve().parents[3]     # <task root>
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
EVALUATION_DIR = PROJECT_ROOT / "evaluation"
