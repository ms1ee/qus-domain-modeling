"""Shared configuration constants for the high-value store operations analytics tool.

All thresholds and business rules that may need tuning are collected here so
that they can be changed without touching the processing logic.
"""

# ---------------------------------------------------------------------------
# Store filtering
# ---------------------------------------------------------------------------
HIGH_VALUE_TYPE = "High Value"

# Private domain types that are considered relevant for high-value analysis.
RELEVANT_PRIVATE_DOMAIN_TYPES = ["Mini Program", "Official Account", "Enterprise WeChat"]

# All private domain types used by the data generator (relevant + one that is filtered out).
ALL_PRIVATE_DOMAIN_TYPES = RELEVANT_PRIVATE_DOMAIN_TYPES + ["App"]

# ---------------------------------------------------------------------------
# Cleansing
# ---------------------------------------------------------------------------
DEFAULT_BRAND_NAME = "Unknown Brand"

# Composite key used for deduplication of sales records.
DEDUP_KEY = ["biz_id", "trans_date", "store_id"]

# ---------------------------------------------------------------------------
# RFM scoring thresholds (industry style, configurable)
#   Recency: days since last transaction, lower is better (score 3 if <= high).
#   Frequency: average monthly number of transactions, higher is better.
#   Monetary: average monthly transaction amount, higher is better.
# ---------------------------------------------------------------------------
RFM_RECENCY_THRESHOLDS = {"high": 30, "medium": 90}
RFM_FREQUENCY_THRESHOLDS = {"high": 8.0, "medium": 3.0}
RFM_MONETARY_THRESHOLDS = {"high": 5000.0, "medium": 1500.0}

# Mapping from (R is high, F is high, M is high) to the segment name.
# Order of the 8 combinations follows the classic RFM model ordering.
SEGMENT_NAMES = {
    (True, True, True): "High-Value Customer",
    (False, True, True): "Important Retention Customer",
    (True, False, True): "Important Development Customer",
    (False, False, True): "Important Recovery Customer",
    (True, True, False): "General Value Customer",
    (False, True, False): "General Retained Customer",
    (True, False, False): "General Development Customer",
    (False, False, False): "General New Customer",
}

# ---------------------------------------------------------------------------
# STL time-series decomposition
# ---------------------------------------------------------------------------
STL_SEASONAL_PERIOD = 12      # months in a seasonal cycle
STL_SEASONAL_SPAN = 7         # loess span for cycle-subseries smoothing (odd, >= 3)
STL_INNER_ITERATIONS = 2      # inner loop iterations of STL

# ---------------------------------------------------------------------------
# Value tag rules: ratio = latest STL trend / average monthly amount
# ---------------------------------------------------------------------------
TREND_GROWTH_RATIO = 1.05
TREND_STABLE_RATIO = 0.95

# ---------------------------------------------------------------------------
# Data detail links
# ---------------------------------------------------------------------------
DETAIL_LINK_SCHEME = "git://"
