"""Statistical analysis: outlier detection, z-score handling, descriptive statistics,
frequency distribution and correlation."""

from typing import Any, Dict, Optional, Tuple

import pandas as pd

OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_MODES = ("mark", "clip", "nan")
MARK_SUFFIX = "_异常标记"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def try_numeric(series: pd.Series) -> Optional[pd.Series]:
    """Return a numeric view of the series, or None if it is not numeric."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    non_null = series.dropna()
    if non_null.empty:
        return None
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.isna().any():
        return None
    return pd.to_numeric(series, errors="coerce")


def is_numeric_column(series: pd.Series) -> bool:
    return try_numeric(series) is not None


def require_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    numeric = try_numeric(df[column])
    if numeric is None:
        raise ValueError(f"字段 '{column}' 不是数值类型。")
    return numeric


def _iqr_bounds_from(numeric: pd.Series) -> Tuple[float, float]:
    values = numeric.dropna()
    if values.empty:
        raise ValueError("字段没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _zscore_bounds_from(numeric: pd.Series, threshold: Optional[float]) -> Tuple[float, float]:
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    values = numeric.dropna()
    if values.empty:
        raise ValueError("字段没有有效数值。")
    mean = float(values.mean())
    std = float(values.std()) if len(values) > 1 else 0.0
    if pd.isna(std):
        std = 0.0
    return mean - threshold * std, mean + threshold * std


def _outlier_mask(numeric: pd.Series, lower: float, upper: float):
    return ((numeric < lower) | (numeric > upper)).to_numpy(dtype=bool)


def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float]:
    """Lower and upper IQR fences of a numeric column."""
    return _iqr_bounds_from(require_numeric(df, column))


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows whose value lies outside the IQR fences."""
    numeric = require_numeric(df, column)
    lower, upper = _iqr_bounds_from(numeric)
    return df[_outlier_mask(numeric, lower, upper)].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Return the rows whose absolute z-score exceeds the threshold."""
    numeric = require_numeric(df, column)
    lower, upper = _zscore_bounds_from(numeric, threshold)
    return df[_outlier_mask(numeric, lower, upper)].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score normalization: (x - mean) / std. Constant columns become 0."""
    numeric = require_numeric(df, column)
    values = numeric.dropna()
    if values.empty:
        raise ValueError("字段没有有效数值。")
    mean = float(values.mean())
    std = float(values.std()) if len(values) > 1 else 0.0
    if not std or pd.isna(std):
        return (numeric - mean) * 0.0
    return (numeric - mean) / std


def apply_outlier_handling(df: pd.DataFrame, column: str, method: str,
                           threshold: Optional[float] = None,
                           handling: str = "mark") -> pd.DataFrame:
    """Detect outliers with 'iqr' or 'zscore' and handle them.

    handling: 'mark' adds a boolean marker column, 'clip' replaces outliers with
    the boundary values, 'nan' replaces outliers with empty values.
    """
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效。")
    if handling not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效。")
    numeric = require_numeric(df, column)
    if method == "iqr":
        lower, upper = _iqr_bounds_from(numeric)
    else:
        lower, upper = _zscore_bounds_from(numeric, threshold)
    mask = _outlier_mask(numeric, lower, upper)
    result = df.copy()
    if handling == "mark":
        result[f"{column}{MARK_SUFFIX}"] = mask
    elif handling == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        result[column] = numeric.mask(mask)
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics for a numeric or categorical column."""
    _check_column(df, column)
    series = df[column]
    numeric = try_numeric(series)
    if numeric is not None:
        values = numeric.dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }
    non_null = series.dropna().astype(str)
    if non_null.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    counts = non_null.value_counts()
    total = int(counts.sum())
    modes = non_null.mode()
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): round(int(v) / total, 6) for k, v in counts.items()},
        "mode": str(modes.iloc[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """Frequency table of a numeric column using equal-width or equal-frequency bins."""
    numeric = require_numeric(df, column).dropna()
    if numeric.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if bins < 1:
        raise ValueError("分箱数量必须大于0。")
    if method == "equal_width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": round(int(count) / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation(df: pd.DataFrame, column_a: str, column_b: str,
                method: str = "pearson") -> Dict[str, Any]:
    """Correlation coefficient between two numeric columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，仅支持 pearson 或 spearman。")
    if column_a == column_b:
        raise ValueError("两个字段不能相同。")
    a = require_numeric(df, column_a)
    b = require_numeric(df, column_b)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足3个，无法计算相关系数。")
    coefficient = pair["a"].corr(pair["b"], method=method)
    if coefficient is None or pd.isna(coefficient):
        raise ValueError("无法计算相关系数（字段可能为常数）。")
    return {"method": method, "coefficient": float(coefficient)}
