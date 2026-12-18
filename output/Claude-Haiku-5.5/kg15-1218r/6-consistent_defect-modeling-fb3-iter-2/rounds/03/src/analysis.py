"""Statistical analysis: outlier detection, Z-score conversion, descriptive statistics,
frequency distribution and correlation."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.data_io import CATEGORICAL_MAX_DISTINCT, NUMERIC_TYPE, classify_column

OUTLIER_FLAG_SUFFIX = "_异常标记"


def _numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    return pd.to_numeric(df[column], errors="coerce")


def is_numerical_field(series: pd.Series) -> bool:
    """Numerical field: numeric type with more than 10 distinct values."""
    if classify_column(series) != NUMERIC_TYPE:
        return False
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    return int(numeric.nunique()) > CATEGORICAL_MAX_DISTINCT


def _iqr_bounds(values: pd.Series):
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _iqr_mask(values: pd.Series) -> pd.Series:
    low, high = _iqr_bounds(values)
    return ((values < low) | (values > high)).fillna(False).astype(bool)


def _zscore(values: pd.Series) -> pd.Series:
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=values.index)
    return (values - values.mean()) / std


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the outlier rows of df using the IQR rule (Q1-1.5*IQR, Q3+1.5*IQR)."""
    values = _numeric(df, column)
    mask = _iqr_mask(values)
    return df.loc[mask].copy()


def mark_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return a copy of df with an added boolean outlier flag column (IQR rule)."""
    values = _numeric(df, column)
    result = df.copy()
    result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = _iqr_mask(values)
    return result


def zscore_transform(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score normalization. Adds a Z-score column and a flag where |z| > threshold."""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = _numeric(df, column)
    z = _zscore(values)
    result = df.copy()
    result[f"{column}_Z分数"] = z.round(6)
    result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = z.abs() > threshold
    return result


def replace_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                     threshold: float = 3.0, strategy: str = "median"):
    """Replace outliers. Returns (new_df, replaced_count).

    method: "iqr" or "zscore" (threshold required for zscore).
    strategy: "median" (replace with median of non-outliers),
              "bound" (clip to the detection bounds),
              "missing" (replace with NaN).
    """
    values = _numeric(df, column)
    if method == "iqr":
        low, high = _iqr_bounds(values)
        mask = _iqr_mask(values)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean, std = values.mean(), values.std(ddof=0)
        if pd.isna(std) or std == 0:
            low, high = mean, mean
        else:
            low, high = mean - threshold * std, mean + threshold * std
        mask = (_zscore(values).abs() > threshold).fillna(False).astype(bool)
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")

    normal = values[~mask].dropna()
    result = df.copy()
    if strategy == "median":
        fill = normal.median() if not normal.empty else np.nan
        new_values = values.mask(mask, fill)
    elif strategy == "bound":
        clipped = values.clip(lower=low, upper=high)
        new_values = values.mask(mask, clipped)
    elif strategy == "missing":
        new_values = values.mask(mask, np.nan)
    else:
        raise ValueError(f"不支持的替换策略：{strategy}")
    result[column] = new_values
    return result, int(mask.sum())


def _most_frequent(values: np.ndarray):
    """Most frequent value; ties resolved by first appearance."""
    counts = {}
    order = []
    for v in values:
        if v not in counts:
            counts[v] = 0
            order.append(v)
        counts[v] += 1
    best = None
    best_count = -1
    for v in order:
        if counts[v] > best_count:
            best = v
            best_count = counts[v]
    return best


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    numerical column: keys "mean", "median", "mode", "std", "range", "quartiles"
    (dict with "25%", "75%"). "std" is the population standard deviation.
    categorical column (and other non-numerical fields): keys "counts", "frequencies"
    (dict[value, number] each), "mode", "unique_count".
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if is_numerical_field(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        arr = values.to_numpy()
        count = len(arr)
        mean_value = float(arr.sum() / count)
        sorted_values = np.sort(arr)
        if count % 2 == 1:
            median_value = float(sorted_values[count // 2])
        else:
            median_value = float((sorted_values[count // 2 - 1] + sorted_values[count // 2]) / 2)
        std_value = float(np.sqrt(np.sum((arr - mean_value) ** 2) / count)) if count else 0.0
        mode_value = _most_frequent(arr)
        return {
            "mean": mean_value,
            "median": median_value,
            "mode": float(mode_value) if mode_value is not None else None,
            "std": std_value,
            "range": float(sorted_values[-1] - sorted_values[0]),
            "quartiles": {
                "25%": float(np.quantile(sorted_values, 0.25)),
                "75%": float(np.quantile(sorted_values, 0.75)),
            },
        }
    counts_series = series.dropna().value_counts()
    total = int(counts_series.sum())
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {str(k): (int(v) / total if total else 0.0)
                   for k, v in counts_series.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """Frequency distribution table for a numerical field.

    method: "equal_width" or "equal_frequency". Columns: 下界, 上界, 频数, 频率.
    """
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有可用于统计的数值。")
    if bin_count < 1:
        raise ValueError("分箱数量必须大于 0。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, freq in counts.items():
        rows.append({
            "下界": float(interval.left),
            "上界": float(interval.right),
            "频数": int(freq),
            "频率": float(freq) / total,
        })
    return pd.DataFrame(rows, columns=["下界", "上界", "频数", "频率"])


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    numeric = pd.DataFrame({c: _numeric(df, c) for c in columns})
    return numeric.corr(method=method)
