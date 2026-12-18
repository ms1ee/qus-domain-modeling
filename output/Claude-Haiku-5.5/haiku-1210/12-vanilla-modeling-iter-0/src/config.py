"""Central configuration for the high-value store operations analytics tool."""

HIGH_VALUE_TYPE = "High Value"
VALID_PRIVATE_DOMAIN_TYPES = ("Headquarters Direct", "Regional Focus")
DEFAULT_BRAND = "Unknown Brand"

# RFM thresholds (configurable industry thresholds).
#   recency_days: (t1, t2)  -> score 3 if recency <= t1, 2 if <= t2, else 1
#   frequency:    (t1, t2)  -> average monthly transactions; 3 if >= t2, 2 if >= t1, else 1
#   monetary:     (t1, t2)  -> average monthly transaction amount; 3 if >= t2, 2 if >= t1, else 1
RFM_THRESHOLDS = {
    "recency_days": (30, 90),
    "frequency": (1.0, 2.0),
    "monetary": (1000.0, 3000.0),
}

# Seasonal period (in months) used by the STL-style decomposition.
STL_PERIOD = 12

# Value-tag ratio thresholds: ratio = recent trend level / average monthly amount.
VALUE_GROWTH_RATIO = 1.10
VALUE_STABLE_RATIO = 0.90

DETAIL_LINK_TEMPLATE = "repo://{git_repo}/detail?store_id={store_id}&date={trans_date}"
