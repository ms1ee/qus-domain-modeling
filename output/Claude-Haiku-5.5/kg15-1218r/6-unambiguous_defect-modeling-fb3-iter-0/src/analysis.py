"""Descriptive statistics, outlier detection, frequency distribution and correlation analysis."""
import pandas as pd

DEFAULT_IQR_MULTIPLIER = 1.5
DEFAULT_Z_THRESHOLD = 3.0
BINNING_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")


def numeric_series(df: pd.DataFrame, column) -> pd.Series:
    """Return the column converted to numeric (invalid values become NaN)."""
    _ensure_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(series: pd.Series, multiplier: float = DEFAULT_IQR_MULTIPLIER):
    """Return (lower, upper) IQR bounds."""
    valid = pd.to_numeric(series, errors="coerce").dropna()
    if valid.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def iqr_outlier_mask(df: pd.DataFrame, column, multiplier: float = DEFAULT_IQR_MULTIPLIER) -> pd.Series:
    series = numeric_series(df, column)
    lower, upper = iqr_bounds(series, multiplier)
    return ((series < lower) | (series > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask]


def zscore_values(series: pd.Series) -> pd.Series:
    """Z-score normalization using the sample standard deviation."""
    valid = pd.to_numeric(series, errors="coerce")
    mean = valid.mean()
    std = valid.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或样本不足，无法进行Z-score计算。")
    return (valid - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column, threshold: float = DEFAULT_Z_THRESHOLD) -> pd.Series:
    z = zscore_values(numeric_series(df, column))
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df: pd.DataFrame, column, threshold: float = DEFAULT_Z_THRESHOLD) -> pd.DataFrame:
    return df.loc[zscore_outlier_mask(df, column, threshold)]


def _natural_sort(values: list) -> list:
    try:
        return sorted(values)
    except TypeError:
        return sorted(values, key=lambda v: str(v))


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """Descriptive statistics for a numerical or categorical column.

    Numerical keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical keys: counts, frequencies (ratios), mode (list), unique_count.
    Categorical keys are the original (non-null) values.
    """
    _ensure_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        valid = pd.to_numeric(series, errors="coerce").dropna()
        if valid.empty:
            raise ValueError("该字段没有有效数值。")
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": std,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }

    observed = series.dropna().tolist()
    raw_counts = {}
    for value in observed:
        raw_counts[value] = raw_counts.get(value, 0) + 1
    keys = _natural_sort(list(raw_counts.keys()))
    counts = {k: raw_counts[k] for k in keys}
    total = sum(counts.values())
    frequencies = {k: (counts[k] / total if total else 0.0) for k in keys}
    if counts:
        top = max(counts.values())
        modes = [k for k in keys if counts[k] == top]
    else:
        modes = []
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": modes,
        "unique_count": len(keys),
    }


def frequency_distribution(df: pd.DataFrame, column, method: str = "width", bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table. method: "width" (equal-width) or "frequency" (equal-frequency)."""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，请选择等宽或等频。")
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    series = numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower": float(interval.left), "upper": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]
    result = pd.DataFrame(rows, columns=["lower", "upper", "count"])
    total = int(result["count"].sum())
    result["rate"] = result["count"] / total if total else 0.0
    return result


def correlation_coefficient(df: pd.DataFrame, col1, col2, method: str = "pearson") -> float:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 Pearson 或 Spearman。")
    pair = pd.concat([numeric_series(df, col1), numeric_series(df, col2)], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足（至少需要 3 条）。")
    return float(pair.iloc[:, 0].corr(pair.iloc[:, 1], method=method))


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix among numerical columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 Pearson 或 Spearman。")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    data = pd.DataFrame({str(c): numeric_series(df, c) for c in columns})
    return data.corr(method=method)
