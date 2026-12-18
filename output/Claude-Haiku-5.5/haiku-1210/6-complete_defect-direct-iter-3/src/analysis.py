"""Statistical analysis: outliers, descriptive statistics, distributions and correlation."""

from __future__ import annotations

import numpy as np
import pandas as pd

BINNING_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def is_numeric_series(series: pd.Series) -> bool:
    """True if the series holds numeric (non-boolean) values."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _check_numeric(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")


def iqr_summary(df: pd.DataFrame, column: str) -> dict:
    """Return Q1, Q3, IQR and the outlier fences (Q1-1.5*IQR, Q3+1.5*IQR)."""
    _check_numeric(df, column)
    series = df[column]
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - 1.5 * iqr,
        "upper": q3 + 1.5 * iqr,
    }


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` lies outside the IQR fences."""
    summary = iqr_summary(df, column)
    series = df[column]
    mask = (series < summary["lower"]) | (series > summary["upper"])
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column: counts, frequencies, mode, unique_count.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column].dropna()
    if is_numeric_series(series):
        if series.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": float(series.std()) if len(series) > 1 else 0.0,
            "range": float(series.max() - series.min()),
            "quartiles": {
                "25%": float(series.quantile(0.25)),
                "75%": float(series.quantile(0.75)),
            },
        }
    counts = series.value_counts(sort=True)
    total = int(counts.sum())
    modes = series.mode()
    return {
        "counts": {k: int(v) for k, v in counts.items()},
        "frequencies": {k: (int(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": modes.iloc[0] if len(modes) else None,
        "unique_count": int(series.nunique()),
    }


def missing_statistics(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Missing-value statistics by field and by record.

    Returns (field_table, record_table).
    """
    total = len(df)
    missing = df.isna().sum().to_numpy().astype(int)
    if total:
        field_ratio = np.round(missing / total * 100, 2)
    else:
        field_ratio = np.zeros(len(missing))
    field_table = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing,
        "缺失比例(%)": field_ratio,
    })

    per_record = df.isna().sum(axis=1)
    counts = per_record.value_counts().sort_index()
    record_ratio = [round(int(c) / total * 100, 2) if total else 0.0 for c in counts.values]
    record_table = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(c) for c in counts.values],
        "占比(%)": record_ratio,
    })
    return field_table, record_table


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency distribution table using equal-width or equal-frequency binning."""
    _check_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于2的整数。")
    series = df[column].dropna()
    if series.empty:
        raise ValueError("该字段没有有效的数值。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    percent = counts.to_numpy() / total * 100
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.to_numpy().astype(int),
        "频率(%)": np.round(percent, 2),
        "累计频率(%)": np.round(np.cumsum(percent), 2),
    })


def correlation_matrix(df: pd.DataFrame, columns: list[str], method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical columns (Pearson or Spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    for col in columns:
        _check_numeric(df, col)
    return df[list(columns)].corr(method=method).round(4)
