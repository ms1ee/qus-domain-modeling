"""Shared configuration constants for the store operations analytics tool.

Thresholds and mappings defined here can be adjusted without touching the
processing logic.
"""

HIGH_VALUE_TYPE = "High Value"
DEFAULT_BRAND_NAME = "Unknown Brand"
UNKNOWN_REPO = "unknown-warehouse"

# Private domain types that are kept by the high-value store filter.
RELEVANT_PRIVATE_DOMAIN_TYPES = [
    "Official Account",
    "Mini Program",
    "Enterprise WeChat",
    "Community Group",
]
# Additional types used only by the simulator (filtered out by the processor).
OTHER_PRIVATE_DOMAIN_TYPES = ["App Member", "Offline Only"]
NON_HIGH_VALUE_TYPES = ["Standard Value", "Low Value"]

ORG_PATHS = [
    "HQ/East China/Shanghai/Flagship",
    "HQ/North China/Beijing/Mall",
    "HQ/South China/Shenzhen/Outlet",
    "HQ/West China/Chengdu/Mall",
]

BRAND_NAMES = [
    "Luxe Atelier",
    "Aurora Jewels",
    "Maison Verde",
    "Crest & Co",
    "Noble Timepiece",
]

# biz_id -> warehouse code (git_repo)
WAREHOUSES = {
    "BIZ001": "wh-east-01",
    "BIZ002": "wh-north-02",
    "BIZ003": "wh-south-03",
}

# RFM scoring thresholds (industry-style fixed values).
# Each dimension: score 3 = best tier, score 1 = worst tier, 2 = medium.
#   recency:   days since last transaction; lower is better.
#              score 3 if <= high (30 days), score 1 if > low (90 days).
#   frequency: average monthly transactions; higher is better.
#              score 3 if >= high (1.0), score 1 if < low (0.5).
#   monetary:  average monthly transaction amount; higher is better.
#              score 3 if >= high (1000), score 1 if < low (300).
# If "high"/"low" is set to None, the threshold falls back to the data quantile
# (high_quantile / low_quantile).
RFM_THRESHOLDS = {
    "recency": {
        "higher_is_better": False,
        "high": 30.0,
        "low": 90.0,
        "high_quantile": 0.33,
        "low_quantile": 0.67,
    },
    "frequency": {
        "higher_is_better": True,
        "high": 1.0,
        "low": 0.5,
        "high_quantile": 0.67,
        "low_quantile": 0.33,
    },
    "monetary": {
        "higher_is_better": True,
        "high": 1000.0,
        "low": 300.0,
        "high_quantile": 0.67,
        "low_quantile": 0.33,
    },
}

# Value tag rule: ratio = STL trend / average monthly amount (monetary)
VALUE_TAG_GROWTH_RATIO = 1.10
VALUE_TAG_DECLINE_RATIO = 0.90
VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

# Seasonal period (months) for STL-style decomposition.
STL_PERIOD = 12

# Data detail link template (repository URI).
DETAIL_LINK_TEMPLATE = "git://{repo}/stores/{store_id}/transactions/{trans_date}"

# (R high, F high, M high) -> segment name.
# Order follows the PRD's segment list (standard RFM 8-quadrant layout):
#   R high/F high/M high -> High-Value Customer
#   R low /F high/M high -> Important Retention Customer
#   R high/F low /M high -> Important Development Customer
#   R low /F low /M high -> Important Recovery Customer
#   R high/F high/M low  -> General Value Customer
#   R low /F high/M low  -> General Retained Customer
#   R high/F low /M low  -> General Development Customer
#   R low /F low /M low  -> General New Customer
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}
