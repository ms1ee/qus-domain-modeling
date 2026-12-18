"""Statistical analysis helpers: outliers, descriptive statistics, distributions, correlations."""
from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from utils import is_numeric_like

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
FREQUENCY_METHODS = ("width", "freq")


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def numeric_series(df: pd.DataFrame, column) -> pd.Series:
    """Return the column as float series (non-convertible values become NaN)."""
    _ensure_column(df, column)
    series = df[column]
    if not is_numeric_like(series):
        raise ValueError(f"字段“{column}”不是数值型字段。")
    return pd.to_numeric(series, errors="coerce").astype(float)


def iqr_bounds(series: pd.Series, multiplier: float = IQR_MULTIPLIER) -> Tuple[float, float, float, float]:
    """Return (lower_bound, upper_bound, q1, q3) using the IQR rule."""
    clean = pd.Series(series).dropna().astype(float)
    if clean.empty:
        raise ValueError("字段没有有效数值。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr, q1, q3


def iqr_outlier_mask(df: pd.DataFrame, column, multiplier: float = IQR_MULTIPLIER) -> pd.Series:
    """Boolean Series (aligned with df.index) marking IQR outliers."""
    values = numeric_series(df, column)
    if values.dropna().empty:
        return pd.Series(False, index=df.index)
    lower, upper, _, _ = iqr_bounds(values, multiplier)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask.to_numpy()].copy()


def _native(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return value


def get_descriptive_stats(df: pd.DataFrame, column) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column -> {"mean", "median", "std" (sample, ddof=1), "range", "quartiles": {"25%", "75%"}}
    Categorical column -> {"counts", "frequencies" (ratios), "mode" (the mode value when unique,
    otherwise a list of all tied modes), "unique_count"}
    """
    _ensure_column(df, column)
    series = df[column]
    if is_numeric_like(series):
        values = numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = len(non_null)
    counts_series = non_null.value_counts(sort=True)
    counts = {_native(k): int(v) for k, v in counts_series.items()}
    frequencies = {_native(k): (int(v) / total if total else 0.0) for k, v in counts_series.items()}
    modes = [_native(m) for m in non_null.mode(dropna=True).tolist()]
    mode_value = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(non_null.nunique(dropna=True)),
    }


def missing_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Missing-value statistics by field and by record."""
    total = int(len(df))
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": str(col),
            "缺失数": missing,
            "缺失比例": missing / total if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例"])
    per_record = df.isna().sum(axis=1)
    distribution = per_record.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(i) for i in distribution.index],
        "记录数": [int(v) for v in distribution.values],
    }, columns=["缺失字段数", "记录数"])
    record_df["占比"] = record_df["记录数"] / total if total else 0.0
    return {
        "field": field_df,
        "record": record_df,
        "total_records": total,
        "records_with_missing": int((per_record > 0).sum()),
    }


def frequency_distribution(df: pd.DataFrame, column, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """Frequency distribution table; method 'width' = equal-width, 'freq' = equal-frequency."""
    values = numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "freq":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cum = counts.values.cumsum()
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else 0.0,
        "累计频数": cum.astype(int),
        "累计频率": cum / total if total else 0.0,
    })


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix among numeric columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段。")
    numeric = pd.DataFrame({c: numeric_series(df, c) for c in columns})
    return numeric.corr(method=method)
