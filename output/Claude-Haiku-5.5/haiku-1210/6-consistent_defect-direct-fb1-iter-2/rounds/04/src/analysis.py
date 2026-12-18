"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""

from collections import Counter

import numpy as np
import pandas as pd

CATEGORY_DISTINCT_LIMIT = 10


def check_column(df, column, numeric=False):
    """Validate that a column exists (and optionally is numeric)."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    if numeric and not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段")


def is_numeric_column(series):
    """True for numeric dtypes excluding booleans."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_numerical_field(series):
    """Numerical field: numeric dtype with more than 10 distinct values."""
    return is_numeric_column(series) and series.dropna().nunique() > CATEGORY_DISTINCT_LIMIT


def _to_python(value):
    return value.item() if hasattr(value, "item") else value


def most_frequent(series):
    """Mode of a series: most frequent non-missing value; ties go to the value appearing first."""
    values = series.dropna().tolist()
    if not values:
        return None
    key, _ = Counter(values).most_common(1)[0]
    return _to_python(key)


def iqr_bounds(series):
    """Return (lower, upper) outlier fences based on the IQR rule."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return float("nan"), float("nan")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    numeric_values = pd.to_numeric(df[column], errors="coerce")
    if numeric_values.dropna().empty and df[column].dropna().shape[0] > 0:
        raise ValueError(f"字段 '{column}' 不是数值字段")
    lower, upper = iqr_bounds(numeric_values)
    mask = (numeric_values < lower) | (numeric_values > upper)
    return df[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical field: mean, median, std, range, quartiles.
    Categorical (or text) field: counts, frequencies, mode, unique_count.
    """
    check_column(df, column)
    series = df[column]
    if is_numerical_field(series):
        values = series.dropna().astype(float)
        q1 = float(values.quantile(0.25)) if len(values) else float("nan")
        q3 = float(values.quantile(0.75)) if len(values) else float("nan")
        std = float(values.std(ddof=1)) if len(values) > 1 else float("nan")
        value_range = float(values.max() - values.min()) if len(values) else float("nan")
        return {
            "mean": float(values.mean()) if len(values) else float("nan"),
            "median": float(values.median()) if len(values) else float("nan"),
            "std": std,
            "range": value_range,
            "quartiles": {"25%": q1, "75%": q3},
        }

    values = series.dropna()
    counts_series = values.value_counts()
    total = int(counts_series.sum())
    counts = {_to_python(k): int(v) for k, v in counts_series.items()}
    frequencies = {
        _to_python(k): (int(v) / total if total else 0.0)
        for k, v in counts_series.items()
    }
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": most_frequent(values),
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table for a numerical field.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    check_column(df, column, numeric=True)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数")
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式必须为 width(等宽) 或 frequency(等频)")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rates = counts.values / total if total else np.zeros(len(counts))
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": np.round(rates, 4),
        "累计频数": np.cumsum(counts.values).astype(int),
    })
    return table


def correlation_matrix(df, method="pearson"):
    """Correlation coefficients among numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    columns = [c for c in df.columns if is_numeric_column(df[c])]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    return df[columns].corr(method=method)


def zscore_normalize(df, column, threshold):
    """Add Z-score column and an outlier flag where |z| > threshold."""
    check_column(df, column, numeric=True)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=df.index)
    else:
        z = (series - mean) / std
    z = z.where(series.notna())
    out = df.copy()
    out[f"{column}_Z分数"] = z
    out[f"{column}_Z异常"] = (z.abs() > threshold).fillna(False)
    return out
