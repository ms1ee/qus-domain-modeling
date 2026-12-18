"""统计分析子包：描述性统计、频数分布、相关系数与 IQR 异常值检测。"""
from src.analysis._common import is_numeric_column
from src.analysis.outliers import detect_outliers_iqr, iqr_bounds, outlier_mask
from src.analysis.descriptive import get_descriptive_stats, describe_all
from src.analysis.distribution import frequency_distribution, correlation_matrix

__all__ = [
    "is_numeric_column",
    "detect_outliers_iqr",
    "iqr_bounds",
    "outlier_mask",
    "get_descriptive_stats",
    "describe_all",
    "frequency_distribution",
    "correlation_matrix",
]
