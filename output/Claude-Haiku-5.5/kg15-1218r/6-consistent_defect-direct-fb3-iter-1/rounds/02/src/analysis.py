"""Statistical analysis: outlier detection, descriptive statistics, distributions."""
import pandas as pd

CATEGORY_MAX_DISTINCT = 10
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def check_column(df, column):
    """Raise ValueError if column does not exist in df."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def numeric_view(series):
    """Return a numeric (float-compatible) version of series, or None if it is not numeric.

    Numeric dtypes are returned as-is (booleans excluded). Object columns whose
    non-missing values are all numeric-convertible are converted.
    """
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    if pd.api.types.is_object_dtype(series):
        non_null = series.dropna()
        if non_null.empty:
            return None
        converted = pd.to_numeric(non_null, errors="coerce")
        if converted.notna().all():
            return pd.to_numeric(series, errors="coerce")
    return None


def is_numeric_column(series):
    """True if the column is numeric (including numeric values stored as objects)."""
    return numeric_view(series) is not None


def check_numeric(df, column):
    """Raise ValueError if column is missing or not numeric."""
    check_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def is_categorical_column(series):
    """Numerical fields with more than 10 distinct values are numerical; others are categorical."""
    numeric = numeric_view(series)
    if numeric is None:
        return True
    return numeric.dropna().nunique() <= CATEGORY_MAX_DISTINCT


def iqr_bounds(series):
    """Return (lower, upper) IQR outlier boundaries for a numeric series."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段没有有效的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    values = pd.to_numeric(df[column], errors="coerce")
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def zscore_normalize(df, column, threshold):
    """Add Z-score column and outlier flag (|z| > threshold) for a numeric column."""
    check_numeric(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    values = pd.to_numeric(df[column], errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或无有效数据，无法进行Z-score标准化。")
    out = df.copy()
    z = (values - mean) / std
    out[f"{column}_zscore"] = z
    out[f"{column}_zscore_outlier"] = z.abs() > threshold
    return out


def get_descriptive_stats(df, column):
    """Descriptive statistics for a numerical or categorical column."""
    check_column(df, column)
    series = df[column]
    numeric = numeric_view(series)
    if numeric is None or numeric.dropna().nunique() <= CATEGORY_MAX_DISTINCT:
        values = series.dropna()
        counts = values.value_counts()
        total = int(counts.sum())
        return {
            "counts": {k: int(v) for k, v in counts.items()},
            "frequencies": {k: (int(v) / total if total else 0.0) for k, v in counts.items()},
            "mode": counts.index[0] if len(counts) else None,
            "unique_count": int(values.nunique()),
        }
    values = numeric.dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效的数值数据。")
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


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width or equal-frequency binning."""
    check_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = pd.to_numeric(df[column], errors="coerce").dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": counts.index.astype(str),
        "count": counts.values.astype(int),
    })
    table["frequency"] = table["count"] / total if total else 0.0
    table["cumulative_count"] = table["count"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix for the given numeric columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关分析至少需要选择2个数值字段。")
    for col in columns:
        check_numeric(df, col)
    return pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns}).astype(float).corr(method=method)
