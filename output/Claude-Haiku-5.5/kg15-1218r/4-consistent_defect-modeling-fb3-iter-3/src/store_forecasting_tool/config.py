"""Shared path and constant configuration for the store forecasting tool."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                           # src
ROOT_DIR = SRC_DIR.parent                              # task root

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = ROOT_DIR / "evaluation"

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
