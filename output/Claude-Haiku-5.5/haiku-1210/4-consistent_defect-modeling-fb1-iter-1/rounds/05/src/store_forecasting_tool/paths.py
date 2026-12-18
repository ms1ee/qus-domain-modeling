"""Central location definitions for the project's files and folders."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                           # src
PROJECT_ROOT = SRC_DIR.parent                          # task root
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
EVALUATION_DIR = PROJECT_ROOT / "evaluation"
