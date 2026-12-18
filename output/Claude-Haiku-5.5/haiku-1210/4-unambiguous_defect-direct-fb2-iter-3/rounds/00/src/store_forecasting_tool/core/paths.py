"""Filesystem locations used by the package."""

from pathlib import Path

# core/paths.py -> core -> store_forecasting_tool -> src
PACKAGE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
