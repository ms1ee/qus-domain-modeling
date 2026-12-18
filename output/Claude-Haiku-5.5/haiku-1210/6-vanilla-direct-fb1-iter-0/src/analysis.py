"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from data_loader import TYPE_NUMERICAL, classify_column

IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0
OUTLIER_METHODS = ("iqr", "zscore")
BIN_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _ensure_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def numeric_values(df: pd.DataFrame, column: Any) -> pd.Series:
    """Return a numerical column as float values; the column must be numerical."""
    _ensure_column(df, column)
    series = df[column]
    if classify_column(series) != TYPE_NUMERICAL:
        raise ValueError(f"字段“{column}”不是数值型字段，无法执行该分析。")
    return pd.to_numeric(series, errors="coerce").astype(float)


def iqr_bounds(values: pd.Series, multiplier: float = IQR_MULTIPLIER) -> Tuple[float, float]:
    """Return the lower and upper IQR outlier bounds."""
    numeric = pd.to_numeric(values, errors="coerce").astype(float)
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def zscore_scores(values: pd.Series) -> pd.Series:
    """Return the Z-score of each value (0 for all valid values when standard deviation is 0)."""
    numeric = pd.to_numeric(values, errors="coerce").astype(float)
    mean = numeric.mean()
    std = numeric.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(numeric.notna(), 0.0, np.nan), index=numeric.index)
    return (numeric - mean) / std


def compute_bounds(values: pd.Series, method: str, threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> Tuple[float, float]:
    """Return outlier bounds for the chosen method ('iqr' or 'zscore')."""
    if method == "iqr":
        return iqr_bounds(values)
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score阈值必须大于0。")
        numeric = pd.to_numeric(values, errors="coerce").astype(float)
        mean = float(numeric.mean())
        std = float(numeric.std())
        if pd.isna(std) or std == 0:
            return mean, mean
        return mean - threshold * std, mean + threshold * std
    raise ValueError("异常值检测方法无效，可选：iqr、zscore。")


def outlier_mask(values: pd.Series, method: str, threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.Series:
    """Return a boolean Series marking outliers."""
    numeric = pd.to_numeric(values, errors="coerce").astype(float)
    low, high = compute_bounds(numeric, method, threshold)
    mask = (numeric < low) | (numeric > high)
    return mask.fillna(False).astype(bool)


def get_outlier_bounds(df: pd.DataFrame, column: Any, method: str = "iqr",
                       threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> Tuple[float, float]:
    """Return the outlier bounds of a numerical column."""
    values = numeric_values(df, column)
    return compute_bounds(values, method, threshold)


def detect_outliers(df: pd.DataFrame, column: Any, method: str = "iqr",
                    threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Return the rows of df whose value in column is an outlier."""
    values = numeric_values(df, column)
    mask = outlier_mask(values, method, threshold)
    return df.loc[mask.values].copy()


def detect_outliers_iqr(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """Return the outlier rows of df for a numerical column using the IQR algorithm."""
    return detect_outliers(df, column, "iqr")


def detect_outliers_zscore(df: pd.DataFrame, column: Any, threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Return the outlier rows of df using a Z-score threshold."""
    return detect_outliers(df, column, "zscore", threshold)


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> dict:
    """Return descriptive statistics for a numerical or categorical column.

    Numerical: keys "mean", "median", "std", "range", "quartiles" ({"25%", "75%"}).
    Categorical: keys "counts", "frequencies", "mode", "unique_count".
    """
    _ensure_column(df, column)
    series = df[column]
    if classify_column(series) == TYPE_NUMERICAL:
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效的数值数据。")
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }
    non_null = series.dropna()
    total = int(len(non_null))
    value_counts = non_null.astype(str).value_counts()
    counts = {str(key): int(value) for key, value in value_counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df: pd.DataFrame, column: Any, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """Build a frequency distribution table using equal-width or equal-frequency binning."""
    if method not in BIN_METHODS:
        raise ValueError("分箱方式无效，可选：width（等宽）、frequency（等频）。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须是正整数。")
    values = numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows: List[Dict[str, Any]] = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": round(count / total, 4) if total else 0.0,
            "累计频率": round(cumulative / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率", "累计频率"])


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[Any]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """Compute the correlation matrix of numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    if not columns:
        columns = [c for c in df.columns if classify_column(df[c]) == TYPE_NUMERICAL]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    data = pd.DataFrame({column: numeric_values(df, column) for column in columns})
    matrix = data.corr(method=method, min_periods=2)
    matrix.index.name = "字段"
    return matrix
