"""Statistical analysis: IQR outliers, descriptive statistics, distributions and correlations."""

import pandas as pd


def require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def numeric_series(df, column):
    """Return the column as float series. Text columns are coerced if most values are numeric."""
    require_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return series.astype(float)
    coerced = pd.to_numeric(series, errors="coerce")
    valid = int(series.notna().sum())
    if valid == 0 or coerced.notna().sum() / valid < 0.9:
        raise ValueError(f"字段 {column} 不是数值型字段，无法执行该操作。")
    return coerced.astype(float)


def iqr_bounds(df, column):
    """Return (lower_bound, upper_bound) computed with the 1.5 * IQR rule."""
    series = numeric_series(df, column)
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    series = numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    mask = ((series < lower) | (series > upper)).fillna(False).values
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """
    Numerical column -> keys: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies, mode, unique_count.
    """
    require_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数据。")
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": float(quartiles.iloc[0]), "75%": float(quartiles.iloc[1])},
        }

    values = series.dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    counts = values.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """
    Frequency distribution table for a numerical column.
    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    series = numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix between numerical columns (pearson or spearman)."""
    method = str(method).lower()
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("请至少选择两个数值字段计算相关系数。")
    data = pd.DataFrame({col: numeric_series(df, col).values for col in columns})
    return data.corr(method=method).round(4)
