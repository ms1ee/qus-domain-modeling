"""统计分析模块：描述统计、异常值检测与数据分布分析。"""
from .descriptive import get_descriptive_stats
from .outliers import (
    detect_outliers_iqr,
    detect_outliers_zscore,
    handle_outliers,
    zscore_normalize,
)
from .distribution import correlation_matrix, frequency_distribution

__all__ = [
    "get_descriptive_stats",
    "detect_outliers_iqr",
    "detect_outliers_zscore",
    "zscore_normalize",
    "handle_outliers",
    "frequency_distribution",
    "correlation_matrix",
]
