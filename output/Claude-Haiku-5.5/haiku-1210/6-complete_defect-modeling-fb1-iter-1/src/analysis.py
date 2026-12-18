"""Outlier detection, normalization, descriptive statistics and distribution analysis."""

import pandas as pd

OUTLIER_HANDLING_MODES = ("mark", "remove", "median", "clip")
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")
OUTLIER_MARK_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric_series(df, column):
    _check_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行该分析。")
    return series


def iqr_bounds(df, column):
    """Return (lower, upper) fence: Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    valid = _numeric_series(df, column).dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = valid.quantile(0.25)
    q3 = valid.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR fences."""
    lower, upper = iqr_bounds(df, column)
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def mark_outliers_iqr(df, column):
    """Return a copy of df with a boolean outlier flag column added."""
    lower, upper = iqr_bounds(df, column)
    result = df.copy()
    series = result[column]
    result[column + OUTLIER_MARK_SUFFIX] = (series < lower) | (series > upper)
    return result


def handle_outliers(df, column, mode):
    """Handle IQR outliers.

    mode: 'mark'   - add a flag column
          'remove' - delete outlier rows
          'median' - replace outliers with the column median
          'clip'   - clip outliers to the IQR fences
    """
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("不支持的异常值处理方式。")
    lower, upper = iqr_bounds(df, column)
    series = df[column]
    is_outlier = (series < lower) | (series > upper)
    result = df.copy()
    if mode == "mark":
        result[column + OUTLIER_MARK_SUFFIX] = is_outlier
    elif mode == "remove":
        result = result[~is_outlier].reset_index(drop=True)
    elif mode == "median":
        result.loc[is_outlier, column] = series.median()
    elif mode == "clip":
        result[column] = series.clip(lower, upper)
    return result


def zscore_normalize(df, column):
    """Add a Z-score normalized column: (x - mean) / std. Constant columns yield 0."""
    series = _numeric_series(df, column)
    mean = series.mean()
    std = series.std()
    result = df.copy()
    if pd.isna(std) or std == 0:
        result[column + ZSCORE_SUFFIX] = 0.0
    else:
        result[column + ZSCORE_SUFFIX] = (series - mean) / std
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: keys 'mean', 'median', 'std', 'range', 'quartiles' ({'25%', '75%'}).
    Categorical column: keys 'counts', 'frequencies', 'mode', 'unique_count'.
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        valid = series.dropna().astype(float)
        if valid.empty:
            raise ValueError("该字段没有有效数值。")
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": float(valid.std()) if len(valid) > 1 else 0.0,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }
    valid = series.dropna()
    value_counts = valid.value_counts()
    total = int(value_counts.sum())
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    mode_value = None if value_counts.empty else str(value_counts.index[0])
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(value_counts.size),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency distribution table with equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if bins < 2:
        raise ValueError("分箱数不能小于 2。")
    valid = _numeric_series(df, column).dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(valid, bins=bins)
    else:
        categories = pd.qcut(valid, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequency = [c / total for c in counts.values]
    cumulative = []
    running = 0.0
    for f in frequency:
        running += f
        cumulative.append(running)
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values,
        "频率": [round(f, 4) for f in frequency],
        "累计频率": [round(c, 4) for c in cumulative],
    })


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numeric columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要选择两个数值字段。")
    for col in columns:
        _numeric_series(df, col)
    return df[columns].astype(float).corr(method=method).round(4)
