"""Statistical analysis module: outliers, descriptive statistics, distribution and correlation."""
import pandas as pd

from data_import import infer_field_type

DISTRIBUTION_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def numeric_values(df, column):
    """Return the column as numbers (non-numeric entries become NaN)."""
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    if values.notna().sum() == 0:
        raise ValueError(f"字段 {column} 不是数值型字段")
    return values


def iqr_bounds(df, column, k=1.5):
    """Return (lower, upper) IQR fences: Q1 - k*IQR and Q3 + k*IQR."""
    values = numeric_values(df, column).dropna()
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - k * iqr), float(q3 + k * iqr)


def iqr_outlier_mask(df, column, k=1.5):
    """Boolean Series marking values outside the IQR fences."""
    lower, upper = iqr_bounds(df, column, k)
    values = numeric_values(df, column)
    return ((values < lower) | (values > upper)).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask.to_numpy()].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics for a numerical or categorical column."""
    _check_column(df, column)
    kind = infer_field_type(df[column])
    if kind == "numerical":
        values = numeric_values(df, column).dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(q1), "75%": float(q3)},
        }
    values = df[column].dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    frequencies = {key: float(count) / total for key, count in counts.items()} if total else {}
    modes = values.mode()
    mode = str(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": {key: int(count) for key, count in counts.items()},
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """Frequency table with equal-width or equal-frequency binning."""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数")
    values = numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower_bound": float(interval.left), "upper_bound": float(interval.right), "frequency": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "frequency"])


def correlation_matrix(df, method="pearson"):
    """Correlation matrix among numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    return numeric.corr(method=method)
