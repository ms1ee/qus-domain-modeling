"""Statistical analysis: outlier detection, Z-score, descriptive statistics,
frequency distribution and correlation coefficients."""
import numpy as np
import pandas as pd


def _require_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _to_numeric(df, column):
    """Return the column as float series (NaN where not convertible)."""
    _require_column(df, column)
    s = df[column]
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    return pd.to_numeric(s, errors="coerce")


def _valid_numeric(df, column):
    s = _to_numeric(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 {column} 中没有有效的数值数据。")
    return s


def iqr_bounds(df, column):
    """Return (Q1, Q3, lower_bound, upper_bound) using the 1.5 x IQR rule."""
    s = _valid_numeric(df, column)
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def outlier_limits(df, column, method="iqr", threshold=3.0):
    """Return (lower, upper) limits for outliers under the given method."""
    if method == "iqr":
        _, _, lower, upper = iqr_bounds(df, column)
        return lower, upper
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        s = _valid_numeric(df, column)
        mean = float(s.mean())
        std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
        if std == 0 or np.isnan(std):
            return mean, mean
        return mean - threshold * std, mean + threshold * std
    raise ValueError("异常值检测方法仅支持 'iqr' 或 'zscore'。")


def outlier_mask(df, column, method="iqr", threshold=3.0):
    """Boolean Series marking outlier positions."""
    s = _to_numeric(df, column)
    lower, upper = outlier_limits(df, column, method, threshold)
    if lower == upper:
        return pd.Series(False, index=df.index)
    return ((s < lower) | (s > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = outlier_mask(df, column, method="iqr")
    return df[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """Return the rows of df whose absolute Z-score exceeds the threshold."""
    mask = outlier_mask(df, column, method="zscore", threshold=threshold)
    return df[mask].copy()


def zscore_normalize(df, column):
    """Return the Z-score (standardized value) series of the column."""
    s = _to_numeric(df, column)
    valid = s.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 中没有有效的数值数据。")
    mean = float(valid.mean())
    std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
    if std == 0 or np.isnan(std):
        return pd.Series(0.0, index=df.index).where(s.notna())
    return (s - mean) / std


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratios), mode (list), unique_count.
    """
    _require_column(df, column)
    s = df[column]
    if pd.api.types.is_numeric_dtype(s):
        v = s.dropna().astype(float)
        if v.empty:
            raise ValueError(f"字段 {column} 中没有有效的数值数据。")
        std = float(v.std(ddof=1)) if len(v) > 1 else 0.0
        return {
            "mean": float(v.mean()),
            "median": float(v.median()),
            "std": std,
            "range": float(v.max() - v.min()),
            "quartiles": {"25%": float(v.quantile(0.25)), "75%": float(v.quantile(0.75))},
        }
    valid = s.dropna()
    counts = valid.value_counts()
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    freq_dict = {k: (int(v) / total if total else 0.0) for k, v in counts.items()}
    if counts.empty:
        modes = []
    else:
        modes = counts.index[counts == counts.max()].tolist()
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": modes,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width ('width') or equal-frequency ('frequency') bins."""
    s = _valid_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数必须大于 0。")
    if method == "width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持 'width'（等宽）或 'frequency'（等频）。")
    counts = cats.value_counts(sort=False)
    total = len(s)
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频数": cumulative,
            "累计频率": (cumulative / total) if total else 0.0,
        })
    return pd.DataFrame(rows)


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation coefficient matrix of numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 'pearson' 或 'spearman'。")
    if columns:
        cols = list(columns)
    else:
        cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in cols})
    return numeric.corr(method=method)
