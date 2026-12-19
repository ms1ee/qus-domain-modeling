"""Statistical analysis: IQR outlier detection, descriptive statistics,
frequency distributions and correlation coefficients."""

from typing import Any, Dict, Optional, Sequence, Tuple

import pandas as pd

from io_utils import infer_column_type

SUPPORTED_CORR_METHODS = ("pearson", "spearman")
SUPPORTED_BIN_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return the column converted to numbers (invalid entries become NaN)."""
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """Return (lower_bound, upper_bound, Q1, Q3) using the 1.5 * IQR rule."""
    numeric = pd.to_numeric(series, errors="coerce")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    values = numeric_series(df, column)
    lower, upper, _, _ = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask.values].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical/date column keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    if infer_column_type(df[column]) == "numerical":
        values = numeric_series(df, column).dropna()
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    values = df[column].dropna().astype(str)
    total = len(values)
    counts = values.value_counts()
    frequencies = counts / total if total else counts
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) for k, v in frequencies.items()},
        "mode": str(counts.index[0]) if len(counts) else None,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency table of a numerical column.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    if method not in SUPPORTED_BIN_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "width":
        binned = pd.cut(values, bins=bins, include_lowest=True)
    else:
        binned = pd.qcut(values, q=bins, duplicates="drop")
    counts = binned.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[str]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical fields (Pearson or Spearman)."""
    if method not in SUPPORTED_CORR_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if columns is None:
        columns = [c for c in df.columns if infer_column_type(df[c]) == "numerical"]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
