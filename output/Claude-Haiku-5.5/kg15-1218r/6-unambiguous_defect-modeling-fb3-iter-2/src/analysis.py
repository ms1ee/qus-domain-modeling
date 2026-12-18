"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""

import pandas as pd


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric_values(df, column):
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    return values


def iqr_bounds(df, column, k=1.5):
    """Return (lower, upper) IQR fences: Q1 - k*IQR and Q3 + k*IQR."""
    values = _numeric_values(df, column)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` lies outside the IQR fences."""
    lower, upper = iqr_bounds(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = (numeric < lower) | (numeric > upper)
    return df[mask].copy()


def zscore_bounds(df, column, threshold=3.0):
    """Return (lower, upper) bounds of mean +/- threshold * std (population std)."""
    values = _numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    if std == 0:
        return mean, mean
    return mean - threshold * std, mean + threshold * std


def detect_outliers_zscore(df, column, threshold=3.0):
    """Return the rows whose absolute Z-score exceeds `threshold`."""
    lower, upper = zscore_bounds(df, column, threshold)
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = (numeric < lower) | (numeric > upper)
    return df[mask].copy()


def zscore_normalize(df, column):
    """Return a Series with the Z-score normalized values of `column`."""
    _check_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    values = numeric.dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    if std == 0:
        return (numeric - mean) * 0.0
    return (numeric - mean) / std


def get_descriptive_stats(df, column):
    """Descriptive statistics for a field.

    Numerical field keys: "mean", "median", "std" (sample std, ddof=1),
    "range", "quartiles" (dict with "25%" and "75%").
    Categorical field keys: "counts", "frequencies" (ratio per value),
    "mode" (modes joined by ", "), "unique_count".
    """
    _check_column(df, column)
    series = df[column]
    non_null = series.dropna()
    if non_null.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")

    numeric = pd.to_numeric(non_null, errors="coerce")
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        numerical = False
    else:
        numerical = bool(numeric.notna().all())

    if numerical:
        values = numeric.dropna()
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

    labels = non_null.map(str)
    counts = labels.value_counts()
    total = int(counts.sum())
    max_count = counts.max()
    modes = [str(value) for value in counts.index[counts == max_count]]
    return {
        "counts": {str(key): int(value) for key, value in counts.items()},
        "frequencies": {str(key): float(value) / total for key, value in counts.items()},
        "mode": ", ".join(modes),
        "unique_count": int(counts.size),
    }


def category_frequency_table(df, column):
    """Frequency table for a categorical field: value, count, rate."""
    _check_column(df, column)
    labels = df[column].dropna().map(str)
    counts = labels.value_counts()
    total = int(counts.sum())
    rows = [
        {"取值": str(value), "频数": int(count), "频率": (count / total) if total else 0.0}
        for value, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["取值", "频数", "频率"])


def frequency_distribution(df, column, method="equalWidth", bins=10):
    """Frequency distribution of a numerical field.

    method: 'equalWidth' (pd.cut) or 'equalFrequency' (pd.qcut).
    """
    values = _numeric_values(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "equalWidth":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equalFrequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持等宽（equalWidth）或等频（equalFrequency）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "下界": float(interval.left),
            "上界": float(interval.right),
            "频数": int(count),
            "频率": (count / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["下界", "上界", "频数", "频率"])


def _method_name(method):
    key = str(method).strip().lower()
    if key not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 Pearson 或 Spearman。")
    return key


def correlation(df, column1, column2, method="Pearson"):
    """Correlation coefficient between two numerical fields (Pearson or Spearman)."""
    _check_column(df, column1)
    _check_column(df, column2)
    pair = pd.DataFrame({
        "a": pd.to_numeric(df[column1], errors="coerce"),
        "b": pd.to_numeric(df[column2], errors="coerce"),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对数据不足 3 条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=_method_name(method))
    if pd.isna(value):
        raise ValueError("相关系数无法计算（可能某字段方差为 0）。")
    return float(value)


def correlation_matrix(df, columns, method="Pearson"):
    """Correlation matrix among several numerical fields."""
    if len(columns) < 2:
        raise ValueError("计算相关矩阵至少需要两个字段。")
    for column in columns:
        _check_column(df, column)
    numeric = pd.DataFrame({
        column: pd.to_numeric(df[column], errors="coerce") for column in columns
    })
    return numeric.corr(method=_method_name(method))
