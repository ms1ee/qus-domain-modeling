"""Statistical analysis: outliers, descriptive statistics, distribution and correlation."""
import pandas as pd


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _check_numeric(df, column):
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise TypeError(f"字段“{column}”不是数值型字段。")


def iqr_bounds(series):
    """Return (lower, upper) IQR outlier boundaries for a numeric series."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有有效的数值可用于计算。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df.loc[mask.fillna(False)].copy()


def zscore(series):
    """Return the Z-score normalised series (population standard deviation)."""
    numeric = pd.to_numeric(series, errors="coerce")
    mean = numeric.mean()
    std = numeric.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (numeric - mean) / std


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        quartiles = values.quantile([0.25, 0.75])
        std = float(values.std()) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    values = series.dropna()
    counts = values.value_counts()
    total = int(counts.sum())
    counts_dict = {key: int(cnt) for key, cnt in counts.items()}
    frequencies = {key: (cnt / total if total else 0.0) for key, cnt in counts.items()}
    mode = counts.index[0] if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(series, bins=10, method="width"):
    """Frequency distribution table using equal-width or equal-frequency binning."""
    if not isinstance(bins, int) or bins <= 0:
        raise ValueError("分箱数量必须为正整数。")
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有有效的数值可用于计算频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequencies = counts.values / total if total else [0.0] * len(counts)
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": frequencies,
        "累计频数": counts.cumsum().values.astype(int),
    })


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix for the given numeric columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    for column in columns:
        _check_numeric(df, column)
    return df[list(columns)].corr(method=method)
