"""Filesystem locations used by the package."""

from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = CORE_DIR.parent              # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent               # src
TASK_ROOT = SRC_DIR.parent                 # task root (sibling of evaluation/)
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
