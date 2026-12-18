"""Statistical analysis: outlier detection, descriptive statistics, distributions and correlations."""
import numpy as np
import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")


def _numeric(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    return pd.to_numeric(df[column], errors="coerce")


def _native_key(value):
    """Convert numpy / other scalars to plain Python values usable as dict keys."""
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def iqr_bounds(df, column):
    """Return the (lower, upper) IQR outlier fences of a numerical column."""
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_mask(df, column):
    """Boolean Series marking IQR outliers, aligned with df.index."""
    lower, upper = iqr_bounds(df, column)
    values = _numeric(df, column)
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    mask = iqr_mask(df, column)
    return df.loc[mask].copy()


def zscore_series(series, ddof=1):
    """Standardize a numerical series: (x - mean) / std. Constant series yield zeros."""
    values = pd.to_numeric(series, errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=ddof)
    if pd.isna(std) or std == 0:
        return values.where(values.isna(), 0.0)
    return (values - mean) / std


def zscore_mask(df, column, threshold=3.0):
    """Boolean Series marking values with |z-score| greater than threshold."""
    z = zscore_series(_numeric(df, column))
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df, column, threshold=3.0):
    """Return the rows of df whose |z-score| in `column` exceeds threshold."""
    mask = zscore_mask(df, column, threshold)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics of a column.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratio 0-1), mode (a single value when
    there is one mode, otherwise a list of tied modes), unique_count.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有可用的数值数据。")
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
    value_counts = non_null.value_counts()
    counts = {_native_key(k): int(v) for k, v in value_counts.items()}
    frequencies = {
        _native_key(k): (float(v) / total if total else 0.0)
        for k, v in value_counts.items()
    }
    modes = [_native_key(m) for m in non_null.mode(dropna=True)]
    mode_value = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(non_null.nunique(dropna=True)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table of a numerical column.

    method: "width" for equal-width bins (pd.cut) or "frequency" for equal-frequency bins (pd.qcut).
    """
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = (result["累计频数"] / total).round(4) if total else 0.0
    return result


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix among the given numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    data = pd.DataFrame({col: _numeric(df, col) for col in columns})
    return data.corr(method=method)
