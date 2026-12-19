"""Outlier detection, Z-score conversion, descriptive statistics,
frequency distribution and correlation analysis."""
import pandas as pd


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _to_numeric(series):
    return pd.to_numeric(series, errors="coerce")


def iqr_bounds(series):
    """Return (q1, q3, lower_bound, upper_bound) computed with the IQR rule."""
    values = _to_numeric(series).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据，无法计算四分位数。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def outlier_mask(series):
    """Boolean Series marking IQR outliers (non-numeric values are not outliers)."""
    values = _to_numeric(series)
    _, _, lower, upper = iqr_bounds(series)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    _check_column(df, column)
    mask = outlier_mask(df[column])
    return df[mask].copy()


def zscore_column(df, column, threshold=3.0):
    """Add Z-score normalized column and an outlier flag based on the threshold."""
    _check_column(df, column)
    if threshold <= 0:
        raise ValueError("Z 分数阈值必须大于 0。")
    values = _to_numeric(df[column])
    mean = values.mean()
    std = values.std(ddof=1)
    result = df.copy()
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=df.index).where(values.notna())
    else:
        z = (values - mean) / std
    result[f"{column}_Z分数"] = z
    result[f"{column}_Z异常"] = (z.abs() > threshold).fillna(False).astype(bool)
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range,
                        quartiles {"25%", "75%"}.
    Categorical column -> keys: counts {value: count}, frequencies {value: ratio},
                          mode (the mode itself when unique, a list when tied),
                          unique_count (number of distinct non-missing values).
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = _to_numeric(series).dropna()
        if values.empty:
            raise ValueError("该字段没有有效的数值数据。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    value_counts = non_null.value_counts()
    total = int(value_counts.sum())
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: (int(v) / total if total else 0.0) for k, v in value_counts.items()}
    if value_counts.empty:
        mode = []
    else:
        max_count = value_counts.max()
        modes = [k for k, v in value_counts.items() if v == max_count]
        mode = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width ('width') or equal-frequency ('frequency') bins."""
    _check_column(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = _to_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法只能是 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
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
        })
    return pd.DataFrame(rows, columns=["区间", "下限", "上限", "频数", "频率", "累计频数"])


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix of the given numerical columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("至少选择两个数值字段计算相关系数。")
    for col in columns:
        _check_column(df, col)
    data = pd.DataFrame({col: _to_numeric(df[col]) for col in columns})
    return data.corr(method=method)
