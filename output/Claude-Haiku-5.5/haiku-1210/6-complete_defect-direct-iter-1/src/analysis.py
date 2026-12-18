"""Statistical analysis: outliers, descriptive statistics, distributions and correlations."""
import pandas as pd

from .data_io import is_numeric_series


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) using Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    clean = pd.Series(series).dropna()
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    _require_numeric(df, column)
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        clean = series.dropna()
        if clean.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }
    clean = series.dropna().astype(str)
    counts = clean.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): (float(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": str(counts.index[0]) if len(counts) else None,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency table for a numeric column.

    method: 'width' (equal-width bins via pd.cut) or 'freq' (equal-frequency via pd.qcut).
    """
    _require_numeric(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    clean = df[column].dropna()
    if clean.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        binned = pd.cut(clean, bins=bins)
    elif method == "freq":
        binned = pd.qcut(clean, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 'width'（等宽）或 'freq'（等频）。")
    counts = binned.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": round(int(count) / total, 4) if total else 0.0,
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数"])


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation coefficient matrix between numeric fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 'pearson' 或 'spearman'。")
    if columns is None:
        numeric_cols = [c for c in df.columns if is_numeric_series(df[c])]
    else:
        for col in columns:
            _require_numeric(df, col)
        numeric_cols = list(columns)
    if len(numeric_cols) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return df[numeric_cols].corr(method=method).round(4)
