"""Statistical analysis: field typing, descriptive statistics, outliers, distributions and correlations."""
from __future__ import annotations

import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

FIELD_NUMERIC = "数值型"
FIELD_CATEGORICAL = "分类型"
FIELD_DATE = "日期型"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须是 DataFrame。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric_values(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def infer_field_type(series: pd.Series) -> str:
    """Return one of FIELD_NUMERIC, FIELD_CATEGORICAL, FIELD_DATE."""
    if pd.api.types.is_bool_dtype(series):
        return FIELD_CATEGORICAL
    non_null = series.dropna()
    if non_null.empty:
        return FIELD_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return FIELD_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return FIELD_DATE
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().all():
        return FIELD_NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return FIELD_DATE
    return FIELD_CATEGORICAL


def iqr_bounds(series: pd.Series, k: float = 1.5) -> Tuple[float, float, float, float]:
    """Return (lower_bound, upper_bound, q1, q3) using the IQR method."""
    values = _numeric_values(series).dropna()
    if values.empty:
        raise ValueError("该字段没有可用于计算的数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _check_column(df, column)
    lower, upper, _, _ = iqr_bounds(df[column])
    values = _numeric_values(df[column])
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if infer_field_type(series) == FIELD_NUMERIC:
        values = _numeric_values(series).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        quartiles = values.quantile([0.25, 0.75])
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    non_null = series.dropna().astype(str)
    value_counts = non_null.value_counts()
    total = int(value_counts.sum())
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {
        str(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()
    }
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(
    df: pd.DataFrame, column: str, method: str = "equal_width", bins: int = 10
) -> pd.DataFrame:
    """Frequency table of a numerical column using equal-width or equal-frequency bins."""
    _check_column(df, column)
    if method not in ("equal_width", "equal_frequency"):
        raise ValueError("分箱方式必须为 equal_width 或 equal_frequency。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = _numeric_values(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows: List[Dict[str, Any]] = [
        {
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
        }
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count"])


def correlation_matrix(
    df: pd.DataFrame,
    columns: Optional[Sequence[str]] = None,
    method: str = "pearson",
) -> pd.DataFrame:
    """Correlation matrix among numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if columns:
        cols = list(columns)
        for col in cols:
            _check_column(df, col)
    else:
        cols = [c for c in df.columns if infer_field_type(df[c]) == FIELD_NUMERIC]
    if len(cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    numeric = pd.DataFrame({c: _numeric_values(df[c]) for c in cols})
    return numeric.corr(method=method)
