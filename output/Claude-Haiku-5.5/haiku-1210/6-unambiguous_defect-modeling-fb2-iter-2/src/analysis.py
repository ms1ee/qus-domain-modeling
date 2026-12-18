"""Outlier detection, Z-score normalization, descriptive statistics and distributions."""
import pandas as pd

from data_processor import detect_field_type

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equalWidth", "equalFrequency")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric(df, column):
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    if values.notna().sum() == 0:
        raise ValueError(f"字段 {column} 没有可用的数值数据。")
    return values


def iqr_bounds(df, column):
    """Return (lower_bound, upper_bound) using the IQR rule (1.5 * IQR)."""
    values = _numeric(df, column).dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value lies outside the IQR bounds."""
    lower, upper = iqr_bounds(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def handle_outliers(df, column, action="mark", replacement=None):
    """Mark outliers in a new column, or replace them.

    action: 'mark' adds boolean column '<column>_outlier';
            'replace' replaces outliers with replacement (default: median of normal values).
    """
    lower, upper = iqr_bounds(df, column)
    values = _numeric(df, column)
    mask = (values < lower) | (values > upper)
    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask
    elif action == "replace":
        if replacement is None:
            normal = values[~mask].dropna()
            if normal.empty:
                raise ValueError("没有非异常值可用于计算替换值。")
            replacement = float(normal.median())
        result[column] = values.where(~mask, replacement)
    else:
        raise ValueError(f"未知的异常值处理方式：{action}")
    return result


def zscore_normalize(df, column, threshold=3.0):
    """Z-score normalise a numerical column and flag values with |z| > threshold."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = _numeric(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为 0，无法进行 Z-score 标准化。")
    z = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = z.abs() > threshold
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: keys 'mean', 'median', 'std' (sample std), 'range',
        'quartiles' ({'25%': q1, '75%': q3}).
    Categorical column: keys 'counts', 'frequencies' (ratio 0-1 per value),
        'mode' (the most frequent value; a list only when several values tie),
        'unique_count' (number of distinct values).
    """
    _check_column(df, column)
    dtype = detect_field_type(df[column])
    if dtype == "numerical":
        values = pd.to_numeric(df[column], errors="coerce").dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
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
    values = df[column].dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    text_values = values.astype(str)
    counts = text_values.value_counts()
    total = int(counts.sum())
    max_count = counts.max()
    modes = [str(v) for v in counts[counts == max_count].index]
    mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="equalWidth", bins=10):
    """Frequency distribution table for a numerical column.

    method: 'equalWidth' (pd.cut) or 'equalFrequency' (pd.qcut).
    Returns DataFrame with columns lower_bound, upper_bound, count, rate.
    """
    if method not in BINNING_METHODS:
        raise ValueError(f"未知的分箱方法：{method}")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须是不小于 2 的整数。")
    values = _numeric(df, column).dropna()
    if values.nunique() < 2:
        raise ValueError("唯一值数量不足，无法进行分箱。")
    if method == "equalWidth":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
            "rate": float(count) / total,
        })
    return pd.DataFrame(rows)


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"未知的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    frame = pd.DataFrame({c: _numeric(df, c) for c in columns})
    return frame.corr(method=method)
