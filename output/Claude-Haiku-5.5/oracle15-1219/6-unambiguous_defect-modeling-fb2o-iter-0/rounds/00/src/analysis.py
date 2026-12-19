"""Statistical analysis, outlier detection and distribution analysis."""

import warnings
from typing import List, Tuple

import numpy as np
import pandas as pd

from src.config import (
    DEFAULT_BIN_COUNT,
    DEFAULT_ZSCORE_THRESHOLD,
    IQR_MULTIPLIER,
    TYPE_DETECTION_THRESHOLD,
)

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return the column converted to numbers (non-numeric values become NaN)."""
    _ensure_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def detect_field_type(series: pd.Series) -> str:
    """Classify a column as numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    numeric_ratio = pd.to_numeric(non_null, errors="coerce").notna().mean()
    if numeric_ratio >= TYPE_DETECTION_THRESHOLD:
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= TYPE_DETECTION_THRESHOLD:
        return DATE
    return CATEGORICAL


# ---------------------------------------------------------------- outliers

def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float]:
    """Return (lower, upper) IQR fence values for a numerical column."""
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据。")
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - IQR_MULTIPLIER * iqr), float(q3 + IQR_MULTIPLIER * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows whose value lies outside the IQR fences."""
    _ensure_column(df, column)
    lower, upper = iqr_bounds(df, column)
    values = numeric_series(df, column)
    mask = values.notna() & ((values < lower) | (values > upper))
    return df.loc[mask].copy()


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return the sample Z-score of each value (NaN stays NaN)."""
    values = numeric_series(df, column)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=df.index)
    return (values - mean) / std


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score normalization of a numerical column."""
    return zscore_series(df, column)


def detect_outliers_zscore(df: pd.DataFrame, column: str,
                           threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Return the rows whose absolute Z-score exceeds the threshold."""
    _ensure_column(df, column)
    z = zscore_series(df, column)
    mask = z.abs() > threshold
    return df.loc[mask.fillna(False)].copy()


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    handling_mode: str = "mark",
                    threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Detect outliers and mark, replace (clip to bounds) or delete them."""
    _ensure_column(df, column)
    if handling_mode not in ("mark", "replace", "delete"):
        raise ValueError("不支持的异常值处理方式。")
    values = numeric_series(df, column)

    if method == "iqr":
        lower, upper = iqr_bounds(df, column)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        valid = values.dropna()
        if valid.empty:
            raise ValueError("该字段没有可用的数值数据。")
        mean = float(valid.mean())
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        lower, upper = mean - threshold * std, mean + threshold * std
    else:
        raise ValueError("不支持的异常值检测方法。")

    mask = (values.notna() & ((values < lower) | (values > upper))).astype(bool)

    if handling_mode == "mark":
        result = df.copy()
        result[f"{column}_is_outlier"] = mask
        return result
    if handling_mode == "replace":
        result = df.copy()
        result[column] = values.clip(lower, upper)
        return result
    result = df.loc[~mask].copy()
    return result.reset_index(drop=True)


# ---------------------------------------------------------- descriptive stats

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics for a numerical or categorical column."""
    _ensure_column(df, column)
    field_type = detect_field_type(df[column])
    if field_type == NUMERICAL:
        values = numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值，无法计算描述性统计。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }

    texts = df[column].dropna().astype(str)
    counts = texts.value_counts()
    total = int(counts.sum())
    if total == 0:
        raise ValueError("该字段没有有效数据，无法计算描述性统计。")
    modes: List[str] = [str(m) for m in counts[counts == counts.max()].index.tolist()]
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": ", ".join(modes),
        "unique_count": int(counts.size),
    }


# ------------------------------------------------------- distribution analysis

def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bin_count: int = DEFAULT_BIN_COUNT) -> pd.DataFrame:
    """Frequency table with equal-width or equal-frequency bins."""
    _ensure_column(df, column)
    if bin_count < 1:
        raise ValueError("分箱数量必须大于 0。")
    values = numeric_series(df, column).dropna().to_numpy(dtype=float)
    if values.size == 0:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    lo, hi = float(values.min()), float(values.max())
    if lo == hi:
        edges = np.array([lo - 0.5, hi + 0.5])
    elif method == "equal_width":
        edges = np.linspace(lo, hi, bin_count + 1)
    elif method == "equal_frequency":
        edges = np.unique(np.quantile(values, np.linspace(0, 1, bin_count + 1)))
        if edges.size < 2:
            edges = np.array([lo, hi])
    else:
        raise ValueError("不支持的分箱方式。")
    counts, edges = np.histogram(values, bins=edges)
    return pd.DataFrame({
        "lower_bound": edges[:-1],
        "upper_bound": edges[1:],
        "count": counts.astype(int),
    })


def correlation(df: pd.DataFrame, column1: str, column2: str, method: str = "pearson") -> float:
    """Correlation coefficient between two numerical columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 Pearson 或 Spearman。")
    pair = pd.DataFrame({
        "x": numeric_series(df, column1),
        "y": numeric_series(df, column2),
    }).dropna()
    if len(pair) < 2:
        raise ValueError("有效数据对不足两组，无法计算相关系数。")
    value = pair["x"].corr(pair["y"], method=method)
    if pd.isna(value):
        raise ValueError("相关系数无法计算（可能某字段方差为 0）。")
    return float(value)


def correlation_matrix(df: pd.DataFrame, columns: List[str], method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix among numerical columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 Pearson 或 Spearman。")
    data = pd.DataFrame({c: numeric_series(df, c) for c in columns})
    return data.corr(method=method)
