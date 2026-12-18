"""Statistical analysis: IQR outliers, descriptive statistics, distributions and correlations."""
from typing import Any, Dict, Tuple

import pandas as pd

BIN_METHODS = ("equal_width", "equal_frequency")
CORR_METHODS = ("pearson", "spearman")


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def is_numerical_series(series: pd.Series) -> bool:
    """Return True when the series is a numeric (non-boolean) series."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """Return (lower fence, upper fence) computed with the 1.5 * IQR rule."""
    values = _to_numeric(series).dropna()
    if values.empty:
        raise ValueError("该字段没有可用于计算的数值")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR fences."""
    _check_column(df, column)
    lower, upper = iqr_bounds(df[column])
    values = _to_numeric(df[column])
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> dict:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if is_numerical_series(series):
        values = _to_numeric(series).dropna()
        if values.empty:
            raise ValueError("该字段没有可用于计算的数值")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    non_null = series.dropna()
    if non_null.empty:
        raise ValueError("该字段没有非空取值")
    counts = non_null.value_counts(sort=True)
    total = int(counts.sum())
    return {
        "counts": {key: int(value) for key, value in counts.items()},
        "frequencies": {key: float(value) / total for key, value in counts.items()},
        "mode": counts.index[0],
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df: pd.DataFrame, column: Any,
                           method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """Frequency table of a numerical column using equal-width or equal-frequency bins."""
    _check_column(df, column)
    if method not in BIN_METHODS:
        raise ValueError(f"不支持的分箱方法: {method}")
    if not 2 <= int(bin_count) <= 100:
        raise ValueError("分箱数量必须在 2 到 100 之间")
    values = _to_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有可用于分箱的数值")
    if method == "equal_width":
        categories = pd.cut(values, bins=int(bin_count), include_lowest=True)
    else:
        categories = pd.qcut(values, q=int(bin_count), duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower_bound": float(interval.left), "upper_bound": float(interval.right), "frequency": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "frequency"])


def correlation(df: pd.DataFrame, column_a: Any, column_b: Any, method: str = "pearson") -> float:
    """Correlation coefficient between two numerical columns."""
    _check_column(df, column_a)
    _check_column(df, column_b)
    if method not in CORR_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    pair = pd.DataFrame({
        "a": _to_numeric(df[column_a]),
        "b": _to_numeric(df[column_b]),
    }).dropna()
    if len(pair) < 2:
        raise ValueError("有效的成对数值不足两条，无法计算相关系数")
    return float(pair["a"].corr(pair["b"], method=method))


def correlation_matrix(df: pd.DataFrame, columns=None, method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix of numerical columns (all numerical columns when columns is None)."""
    if method not in CORR_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if columns is None:
        columns = [c for c in df.columns if is_numerical_series(df[c])]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关矩阵至少需要两个数值字段")
    numeric = pd.DataFrame({c: _to_numeric(df[c]) for c in columns})
    return numeric.corr(method=method)
