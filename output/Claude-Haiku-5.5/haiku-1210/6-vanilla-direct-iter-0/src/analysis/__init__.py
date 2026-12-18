"""Statistical analysis."""

from .stats import (
    DIST_METHODS,
    CORR_METHODS,
    detect_outliers_iqr,
    get_descriptive_stats,
    frequency_distribution,
    correlation_matrix,
)

__all__ = [
    "DIST_METHODS",
    "CORR_METHODS",
    "detect_outliers_iqr",
    "get_descriptive_stats",
    "frequency_distribution",
    "correlation_matrix",
]
