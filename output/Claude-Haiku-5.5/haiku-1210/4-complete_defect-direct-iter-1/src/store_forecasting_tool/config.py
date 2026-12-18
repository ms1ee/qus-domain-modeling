"""Path locations and default configuration constants."""
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                           # src
ROOT_DIR = SRC_DIR.parent                              # task root

DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"
EVALUATION_DIR = ROOT_DIR / "evaluation"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# Base probability that an in-store visitor converts into an order (before subsidy effect).
ORDER_CONVERSION_BASE = 0.6

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5
MAX_PAYBACK_MONTHS = 999.0          # sentinel used when a store never pays back
MAX_BREAK_EVEN_ORDERS = 1e9         # sentinel used when contribution per order is not positive
