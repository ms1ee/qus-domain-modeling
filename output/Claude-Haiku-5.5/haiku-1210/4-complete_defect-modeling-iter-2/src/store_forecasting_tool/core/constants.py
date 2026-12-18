"""Shared paths and default parameters."""

from pathlib import Path

# src/store_forecasting_tool/core/constants.py -> parents[2] is src/
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

# Forecast model defaults
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Keys used in Project.forecast_settings
SETTING_SUBSIDY_RATE = "platform_subsidy_rate"
SETTING_PRICE_ELASTICITY = "price_elasticity_coefficient"
SETTING_CATEGORY_INFLUENCE = "category_influence_factor"

# Financial model constants
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_TARGET_MONTHS = 36
