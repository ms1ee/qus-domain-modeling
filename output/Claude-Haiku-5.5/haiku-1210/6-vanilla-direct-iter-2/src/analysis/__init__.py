"""统计分析模块：描述性统计、异常检测、分布分析与相关性分析。"""

from analysis.outliers import detect_outliers_iqr, outlier_mask, to_numeric_series
from analysis.statistics import (
    CATEGORICAL,
    DATE,
    NUMERICAL,
    correlation_matrix,
    detect_field_type,
    frequency_distribution,
    get_descriptive_stats,
)

__all__ = [
    "CATEGORICAL",
    "DATE",
    "NUMERICAL",
    "correlation_matrix",
    "detect_field_type",
    "detect_outliers_iqr",
    "frequency_distribution",
    "get_descriptive_stats",
    "outlier_mask",
    "to_numeric_series",
]
