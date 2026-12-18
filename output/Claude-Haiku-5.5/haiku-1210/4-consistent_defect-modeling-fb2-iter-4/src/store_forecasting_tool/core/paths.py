"""Shared filesystem locations used by the store forecasting tool."""

from pathlib import Path

# <task root>/src/store_forecasting_tool/core/paths.py -> parents[2] is src/
SRC_DIR = Path(__file__).resolve().parents[2]
TASK_ROOT = SRC_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"
