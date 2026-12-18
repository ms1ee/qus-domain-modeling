"""Shared configuration constants for the high-value store operations analytics tool."""

# Store filtering
HIGH_VALUE_TYPE = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]

# Data cleansing
DEFAULT_BRAND_NAME = "Unknown Brand"

# Industry-style RFM thresholds (configurable).
# Recency: days since the last transaction (lower is better).
# Frequency: average transactions per month (higher is better).
# Monetary: average monthly transaction amount (higher is better).
RFM_THRESHOLDS = {
    "recency_high": 30,
    "recency_mid": 90,
    "frequency_high": 4.0,
    "frequency_mid": 2.0,
    "monetary_high": 5000.0,
    "monetary_mid": 1000.0,
}

# Time-series decomposition
STL_PERIOD = 12

# High-value attribute tags: ratio = STL trend / average monthly amount
VALUE_TAG_THRESHOLDS = {
    "growth_ratio": 1.05,
    "stable_ratio": 0.95,
}
VALUE_TAG_GROWTH = "Growth High Value"
VALUE_TAG_STABLE = "Stable High Value"
VALUE_TAG_POTENTIAL = "Potential High Value"

# RFM segment names, ordered by the (R, F, M) high-flag binary code
# (R high, F high, M high) = (1,1,1), (0,1,1), (1,0,1), (0,0,1), (1,1,0), (0,1,0), (1,0,0), (0,0,0)
SEGMENT_NAMES = [
    "High-Value Customer",
    "Important Retention Customer",
    "Important Development Customer",
    "Important Recovery Customer",
    "General Value Customer",
    "General Retained Customer",
    "General Development Customer",
    "General New Customer",
]

SEGMENT_MAP = {
    (1, 1, 1): "High-Value Customer",
    (0, 1, 1): "Important Retention Customer",
    (1, 0, 1): "Important Development Customer",
    (0, 0, 1): "Important Recovery Customer",
    (1, 1, 0): "General Value Customer",
    (0, 1, 0): "General Retained Customer",
    (1, 0, 0): "General Development Customer",
    (0, 0, 0): "General New Customer",
}
