"""Statistical analysis: descriptive statistics, outliers, distribution,
correlation and record-level missing value summary."""
import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

NUMERICAL_MIN_DISTINCT = 10  # more than this many distinct values -> numerical field


def is_numeric_series(series):
    """True for numeric (non-boolean) series."""
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def is_numerical_field(series):
    """Numerical field: numeric type with more than 10 distinct values."""
    return is_numeric_series(series) and series.nunique(dropna=True) > NUMERICAL_MIN_DISTINCT


def _check_numeric_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段")


def _py(value):
    """Convert numpy scalars to native Python values."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(series):
    """Return (lower_bound, upper_bound, q1, q3, iqr) using the 1.5*IQR rule."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3, iqr


def get_descriptive_stats(df, column):
    """Descriptive statistics for one column.

    Numerical fields (more than 10 distinct values) return keys:
        mean, median, std, range, quartiles ({"25%", "75%"}).
    Other fields (categorical or text) return keys:
        counts, frequencies, mode, unique_count.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if is_numerical_field(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值")
        std = float(values.std()) if len(values) > 1 else 0.0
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

    valid = series.dropna()
    value_counts = valid.value_counts(sort=True)
    total = int(value_counts.sum())
    counts = {_py(k): int(c) for k, c in value_counts.items()}
    frequencies = {_py(k): (c / total if total else 0.0) for k, c in counts.items()}
    mode = _py(valid.mode().iloc[0]) if not valid.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def detect_outliers_iqr(df, column):
    """Return the rows of ``df`` whose value in ``column`` is an IQR outlier."""
    _check_numeric_column(df, column)
    series = df[column]
    lower, upper, _, _, _ = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width or equal-frequency bins."""
    _check_numeric_column(df, column)
    if bins < 2:
        raise ValueError("分组数必须不小于 2")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = 0
    rows = []
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": round(int(count) / total, 4) if total else 0.0,
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数"])


def correlation_matrix(df, method="pearson"):
    """Correlation coefficient matrix among numeric columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman")
    numeric_cols = [c for c in df.columns if is_numeric_series(df[c])]
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    return df[numeric_cols].corr(method=method).round(4)


def missing_summary(df):
    """Record-level missing value statistics (no per-field statistics)."""
    total = len(df)
    missing_per_record = df.isna().sum(axis=1)
    records_with_missing = int((missing_per_record > 0).sum())
    distribution = {
        int(k): int(v)
        for k, v in missing_per_record.value_counts().sort_index().items()
    }
    return {
        "total_records": total,
        "records_with_missing": records_with_missing,
        "complete_records": total - records_with_missing,
        "missing_record_ratio": (records_with_missing / total) if total else 0.0,
        "missing_count_distribution": distribution,
    }
