"""Shared paths, default model parameters and industry benchmarks."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent
TASK_ROOT = SRC_DIR.parent

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"
EVALUATION_DIR = TASK_ROOT / "evaluation"

# Default forecast parameters (adjustable per project)
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Model constants
BASE_ORDER_CONVERSION = 0.85      # share of in-store customers who place an order at list price
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36          # straight-line depreciation horizon for initial investment
CATEGORY_RATIO_TOLERANCE = 0.01

# Exposure multipliers by business district type (matched by keyword)
LOCATION_FACTORS = {
    "transport": 1.20,
    "commercial": 1.20,
    "mall": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "school": 1.00,
    "community": 0.95,
    "residential": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Industry benchmark ranges (low, high) for critical metrics
INDUSTRY_BENCHMARKS = {
    "conversion_rate": (0.20, 0.50),
    "ingredient_cost_ratio": (0.25, 0.35),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.10, 0.20),
    "platform_fee_rate": (0.03, 0.08),
    "labor_cost_ratio": (0.20, 0.30),
    "rent_ratio": (0.05, 0.12),
    "marketing_ratio": (0.02, 0.05),
    "gross_profit_margin": (0.60, 0.75),
    "payback_period_months": (0.0, 24.0),
}
