"""Statistical analysis: IQR outlier detection, descriptive statistics,
frequency distributions and correlation coefficients."""

from typing import Any, Dict, Tuple

import pandas as pd

from src.data_io import FIELD_TYPE_NUMERICAL, infer_field_type

BINNING_METHODS = ("equalWidth", "equalFrequency")
CORRELATION_METHODS = ("Pearson", "Spearman")


class AnalysisError(ValueError):
    """Raised when an analysis cannot be performed on the given data."""


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise AnalysisError(f"字段 '{column}' 不存在。")


def _ensure_numerical(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if infer_field_type(df[column]) != FIELD_TYPE_NUMERICAL:
        raise AnalysisError(f"字段 '{column}' 不是数值型字段，无法执行该分析。")


def _numeric_values(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").dropna().astype(float)


def compute_iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float, float]:
    """Return (Q1, Q3, IQR, lower_bound, upper_bound) using the 1.5 * IQR rule."""
    values = _numeric_values(series)
    if values.empty:
        raise AnalysisError("没有可用的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, iqr, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _ensure_numerical(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    _, _, _, lower, upper = compute_iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    return df.loc[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical/date column keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if infer_field_type(series) == FIELD_TYPE_NUMERICAL:
        values = _numeric_values(series)
        if values.empty:
            raise AnalysisError("没有可用的数值数据。")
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
    non_null = series.dropna()
    counts = non_null.value_counts()
    total = int(counts.sum())
    counts_dict = {key: int(value) for key, value in counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts_dict.items()}
    modes = non_null.mode()
    mode_value = str(modes.iloc[0]) if len(modes) else ""
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equalWidth", bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table using equal-width or equal-frequency binning."""
    _ensure_numerical(df, column)
    if method not in BINNING_METHODS:
        raise AnalysisError("不支持的分箱方法。")
    if not isinstance(bins, int) or bins < 1:
        raise AnalysisError("分箱数必须为正整数。")
    values = _numeric_values(df[column])
    if values.empty:
        raise AnalysisError("没有可用的数值数据。")
    if method == "equalWidth":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequencies = counts / total if total else counts * 0.0
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.astype(int).values,
        "频率": frequencies.round(4).values,
        "累计频数": counts.cumsum().astype(int).values,
    })


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "Pearson") -> pd.DataFrame:
    """Correlation coefficient matrix (Pearson or Spearman) among numerical columns."""
    if method not in CORRELATION_METHODS:
        raise AnalysisError("相关系数方法仅支持 Pearson 或 Spearman。")
    if len(columns) < 2:
        raise AnalysisError("计算相关系数至少需要两个数值字段。")
    data = {}
    for col in columns:
        _ensure_numerical(df, col)
        data[col] = pd.to_numeric(df[col], errors="coerce")
    frame = pd.DataFrame(data)
    return frame.corr(method=method.lower())
