"""Filesystem locations used by the application."""

from pathlib import Path

# .../<task root>/src/store_forecasting_tool/core/paths.py
PACKAGE_DIR: Path = Path(__file__).resolve().parents[1]   # src/store_forecasting_tool
SRC_DIR: Path = PACKAGE_DIR.parent                         # src
TASK_ROOT: Path = SRC_DIR.parent                           # task root

DATA_DIR: Path = SRC_DIR / "data"
PROJECTS_DIR: Path = DATA_DIR / "projects"
TEMPLATE_CSV_PATH: Path = DATA_DIR / "template.csv"
EVALUATION_DIR: Path = TASK_ROOT / "evaluation"
