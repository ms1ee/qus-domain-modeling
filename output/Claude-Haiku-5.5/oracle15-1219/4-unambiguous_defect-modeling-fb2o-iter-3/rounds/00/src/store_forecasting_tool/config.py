"""Shared paths and default model parameters."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                            # src
TASK_ROOT = SRC_DIR.parent                              # task root

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
