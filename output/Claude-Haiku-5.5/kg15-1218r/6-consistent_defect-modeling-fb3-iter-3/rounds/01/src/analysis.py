"""Statistical analysis: descriptive statistics, IQR outliers, distributions and correlations."""

from typing import Any, Dict, Optional, Tuple

import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
IQR_MULTIPLIER = 1.5
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _py(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def is_numeric_column(df: pd.DataFrame, column: str) -> bool:
    _check_column(df, column)
    series = df[column]
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def to_numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    if values.isna().all() and df[column].notna().any():
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return values


def _numeric_view(df: pd.DataFrame, column: str) -> Optional[pd.Series]:
    """Non-missing values as floats if the whole column is numeric (dtype or convertible text)."""
    _check_column(df, column)
    raw = df[column]
    if pd.api.types.is_bool_dtype(raw):
        return None
    non_null = raw.dropna()
    if non_null.empty:
        return None
    if pd.api.types.is_numeric_dtype(raw):
        return non_null.astype(float)
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.isna().any():
        return None
    return converted.astype(float)


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - IQR_MULTIPLIER * iqr), float(q3 + IQR_MULTIPLIER * iqr)


def iqr_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """Boolean mask of IQR outliers for a numerical column."""
    values = to_numeric_series(df, column)
    lower, upper = iqr_bounds(values)
    return (values < lower) | (values > upper)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` is an IQR outlier."""
    mask = iqr_mask(df, column)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column (more than 10 distinct values): keys mean, median, std, range, quartiles.
    Categorical column (otherwise): keys counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    numeric = _numeric_view(df, column)
    if numeric is not None and numeric.nunique() > CATEGORICAL_MAX_DISTINCT:
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": float(numeric.std()),
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(numeric.quantile(0.25)),
                "75%": float(numeric.quantile(0.75)),
            },
        }
    series = df[column].dropna()
    counts = series.value_counts(sort=True)
    total = int(counts.sum())
    counts_dict = {_py(k): int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = _py(counts.index[0]) if len(counts) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(series.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """Frequency distribution table using equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    if bin_count < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lowerBound": float(interval.left),
            "upperBound": float(interval.right),
            "count": int(count),
            "frequencyRate": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["lowerBound", "upperBound", "count", "frequencyRate"])


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    data = pd.DataFrame({c: to_numeric_series(df, c) for c in columns})
    return data.corr(method=method)


def correlation_pair(df: pd.DataFrame, column1: str, column2: str,
                     method: str = "pearson") -> Dict[str, Any]:
    matrix = correlation_matrix(df, [column1, column2], method)
    return {"method": method, "coefficient": float(matrix.iloc[0, 1])}
