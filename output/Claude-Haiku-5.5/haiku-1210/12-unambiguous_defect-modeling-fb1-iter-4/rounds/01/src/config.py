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

# RFM scoring thresholds.
# If "high"/"low" is None, the threshold is taken from the data quantile
# (high_quantile / low_quantile). Numeric values override the quantile.
# higher_is_better=False means a smaller value is better (recency).
RFM_THRESHOLDS = {
    "recency": {
        "higher_is_better": False,
        "high": None,
        "low": None,
        "high_quantile": 0.33,
        "low_quantile": 0.67,
    },
    "frequency": {
        "higher_is_better": True,
        "high": None,
        "low": None,
        "high_quantile": 0.67,
        "low_quantile": 0.33,
    },
    "monetary": {
        "higher_is_better": True,
        "high": None,
        "low": None,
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

# (R high, F high, M high) -> segment name
SEGMENT_MAP = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General New Customer",
    (False, False, False): "General Development Customer",
}
