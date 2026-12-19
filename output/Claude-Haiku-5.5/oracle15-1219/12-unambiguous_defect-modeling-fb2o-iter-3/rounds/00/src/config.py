"""Central configuration for the high-value store operations analytics tool.

All business thresholds and labels used across the pipeline are defined here so
that they can be adjusted without touching the processing logic.
"""

# Store classification
HIGH_VALUE_LABEL = "High Value"
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]
OTHER_PRIVATE_DOMAIN_TYPES = ["Offline Only", "App Member"]

# Cleansing
DEFAULT_BRAND_NAME = "Unknown Brand"

# RFM scoring thresholds (configurable industry thresholds).
# Recency: lower number of days is better, so score 3 when recency <= high.
RECENCY_THRESHOLDS = {"high": 90, "mid": 180}
# Frequency: average transactions per month, higher is better.
FREQUENCY_THRESHOLDS = {"high": 1.0, "mid": 0.5}
# Monetary: average monthly transaction amount, higher is better.
MONETARY_THRESHOLDS = {"high": 5000.0, "mid": 1000.0}

# Segment mapping keyed by (R is high, F is high, M is high).
# A dimension counts as high only when its score is 3.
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

# Time-series decomposition
STL_PERIOD = 12

# Value tag rules (ratio = STL trend / average monthly amount)
GROWTH_TREND_RATIO = 1.05
STABLE_TREND_RATIO = 0.95
STALE_RECENCY_DAYS = 180

# Repository URI scheme for drill-down links
DETAIL_URI_SCHEME = "repo"
