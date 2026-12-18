"""Filesystem locations used by the tool."""
from pathlib import Path

# core/paths.py -> core -> store_forecasting_tool -> src -> task root
ROOT_DIR = Path(__file__).resolve().parents[3]
SRC_DIR = ROOT_DIR / "src"
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = ROOT_DIR / "evaluation"
