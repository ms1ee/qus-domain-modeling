"""Outlier detection, Z-score normalization, descriptive statistics,
frequency distribution, correlation and missing value reporting."""

import numpy as np
import pandas as pd

from data_loader import DATA_TYPE_NUMERIC, infer_data_type
from data_processor import value_to_text

ZSCORE_SUFFIX = "_Z分数"
OUTLIER_FLAG_SUFFIX = "_异常标记"
OUTLIER_HANDLING_MODES = ("mark", "clip", "replace", "delete")
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _check_column(df, column):
    if df is None:
        raise ValueError("没有可分析的数据。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def to_numeric_series(df, column):
    """Return the column as float Series; raise ValueError if it contains non-numeric text."""
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    numeric = pd.to_numeric(series, errors="coerce")
    lost = int(numeric.isna().sum()) - int(series.isna().sum())
    if lost > 0:
        raise ValueError(f"字段“{column}”包含无法转换为数值的内容。")
    return numeric.astype(float)


def compute_iqr_bounds(values):
    """Compute Q1, Q3, IQR and the 1.5*IQR outlier fences."""
    clean = values.dropna()
    if clean.empty:
        raise ValueError("字段没有有效数值。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - 1.5 * iqr,
        "upper": q3 + 1.5 * iqr,
    }


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` lies outside the IQR fences."""
    values = to_numeric_series(df, column)
    bounds = compute_iqr_bounds(values)
    mask = (values < bounds["lower"]) | (values > bounds["upper"])
    return df.loc[mask].copy()


def summarize_iqr_outliers(df, column):
    """Return an OutlierDetectionResult-like dict for the IQR method."""
    values = to_numeric_series(df, column)
    bounds = compute_iqr_bounds(values)
    mask = (values < bounds["lower"]) | (values > bounds["upper"])
    return {
        "method": "IQR",
        "lower_bound": bounds["lower"],
        "upper_bound": bounds["upper"],
        "q1": bounds["q1"],
        "q3": bounds["q3"],
        "outlier_count": int(mask.sum()),
    }


def handle_outliers(df, column, mode, replacement=None):
    """Handle IQR outliers.

    mode:
      "mark"    - add a boolean column flagging outliers
      "clip"    - clip values to the IQR fences
      "replace" - replace outliers with `replacement`
      "delete"  - delete outlier records
    """
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    values = to_numeric_series(df, column)
    bounds = compute_iqr_bounds(values)
    lower, upper = bounds["lower"], bounds["upper"]
    outlier_mask = (values < lower) | (values > upper)

    result = df.copy()
    if mode == "mark":
        result[column + OUTLIER_FLAG_SUFFIX] = outlier_mask
    elif mode == "clip":
        result[column] = values.clip(lower=lower, upper=upper)
    elif mode == "replace":
        if replacement is None:
            raise ValueError("替换模式需要提供替换值。")
        result[column] = values.mask(outlier_mask, float(replacement))
    else:
        result = result.loc[~outlier_mask].copy()
    return result


def zscore_normalize(df, column):
    """Z-score normalization. Returns (new_df, mean, std); population std (ddof=0)."""
    values = to_numeric_series(df, column)
    clean = values.dropna()
    if clean.empty:
        raise ValueError("字段没有有效数值。")
    mean = float(clean.mean())
    std = float(clean.std(ddof=0))
    if not np.isfinite(std) or std == 0:
        raise ValueError("标准差为 0，无法进行 Z-score 标准化。")
    result = df.copy()
    result[column + ZSCORE_SUFFIX] = (values - mean) / std
    return result, mean, std


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> {"mean", "median", "std", "range", "quartiles": {"25%", "75%"}}
    Categorical column -> {"counts", "frequencies", "mode", "unique_count"}
    """
    _check_column(df, column)
    series = df[column]

    if infer_data_type(series) == DATA_TYPE_NUMERIC:
        values = to_numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    texts = series.dropna().map(value_to_text)
    total = len(texts)
    if total == 0:
        raise ValueError("该字段没有有效值。")
    counts = texts.value_counts()
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency distribution with equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")

    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix between the given numeric columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    frame = pd.DataFrame({c: to_numeric_series(df, c) for c in columns})
    return frame.corr(method=method)


def correlation_coefficient(df, column1, column2, method="pearson"):
    """Correlation coefficient between two numeric fields (pairwise complete rows)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if column1 == column2:
        raise ValueError("请选择两个不同的字段。")
    frame = pd.DataFrame({
        column1: to_numeric_series(df, column1),
        column2: to_numeric_series(df, column2),
    }).dropna()
    if len(frame) < 2:
        raise ValueError("有效配对记录不足，无法计算相关系数。")
    return float(frame[column1].corr(frame[column2], method=method))


def missing_value_report(df):
    """Missing value statistics by field and by record."""
    if df is None:
        raise ValueError("没有可分析的数据。")
    total_cells = int(df.shape[0] * df.shape[1])
    total_missing = int(df.isna().sum().sum())
    field_missing = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(df[c].isna().sum()) for c in df.columns],
        "缺失比例": [float(df[c].isna().mean()) if len(df) else 0.0 for c in df.columns],
    })
    record_missing = df.isna().sum(axis=1)
    return {
        "total_cells": total_cells,
        "total_missing_count": total_missing,
        "field_missing": field_missing,
        "record_missing_count": int((record_missing > 0).sum()),
        "record_missing": record_missing,
        "total_records": int(len(df)),
    }
