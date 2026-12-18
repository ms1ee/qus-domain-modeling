"""Filesystem locations used throughout the tool."""
from pathlib import Path

# <task root>/src/store_forecasting_tool/core/paths.py -> parents[3] is the task root
TASK_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"
