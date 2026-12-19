"""Statistical analysis: descriptive statistics, outlier detection, distributions and correlations."""

import pandas as pd


def _py(value):
    """Convert numpy scalars to native python values."""
    return value.item() if hasattr(value, "item") else value


def _get_series(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def _get_numeric_series(df, column):
    series = _get_series(df, column)
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return series
    converted = pd.to_numeric(series, errors="coerce")
    if series.notna().any() and converted.notna().sum() == series.notna().sum():
        return converted
    raise ValueError(f"字段 '{column}' 不是数值字段。")


def iqr_bounds(series, k=1.5):
    """Return (lower, upper) outlier bounds based on the IQR algorithm."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return float("nan"), float("nan")
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - k * iqr), float(q3 + k * iqr)


def zscore_series(series):
    """Z-score normalization of a numeric series: (x - mean) / sample std."""
    s = pd.to_numeric(series, errors="coerce")
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.isna(std) or std == 0:
        return s * 0.0
    return (s - mean) / std


def zscore_bounds(series, threshold=3.0):
    """Return (lower, upper) bounds: mean -/+ threshold * sample std."""
    s = pd.to_numeric(series, errors="coerce")
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.isna(mean) or pd.isna(std):
        return float("nan"), float("nan")
    return float(mean - threshold * std), float(mean + threshold * std)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    series = _get_numeric_series(df, column)
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """Return the rows of df whose absolute Z-score exceeds threshold."""
    series = _get_numeric_series(df, column)
    z = zscore_series(series)
    mask = z.abs() > threshold
    return df[mask.fillna(False)].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: keys "mean", "median", "std" (sample), "range", "quartiles" ({"25%", "75%"}).
    Categorical column: keys "counts", "frequencies" (ratio per value), "mode", "unique_count".
        "mode" is the single most frequent value when there is exactly one mode;
        it is a list of all tied modes when there are several; None when there is no valid value.
    """
    series = _get_series(df, column)
    is_numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if is_numeric:
        clean = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        n = len(clean)
        if n == 0:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std(ddof=1)) if n > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    clean = series.dropna()
    total = int(len(clean))
    value_counts = clean.value_counts(sort=True)
    counts = {_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if counts:
        top = max(counts.values())
        tied = [k for k, v in counts.items() if v == top]
        mode = tied[0] if len(tied) == 1 else tied
    else:
        mode = None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width ('width') or equal-frequency ('frequency') bins."""
    if bins < 1:
        raise ValueError("分箱数必须大于等于 1。")
    series = _get_numeric_series(df, column).dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式只能是 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    result["频率(%)"] = (result["频数"] / total * 100).round(2) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns=None, method="pearson"):
    """Correlation coefficient matrix between numeric fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns
                   if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段计算相关系数。")
    for col in columns:
        _get_series(df, col)
    data = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return data.corr(method=method)
