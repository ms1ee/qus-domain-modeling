"""统计分析：描述统计、IQR / Z-score 异常检测、频数分布、相关系数。"""

import pandas as pd

IQR_MULTIPLIER = 1.5
DEFAULT_Z_THRESHOLD = 3.0
DISTRIBUTION_METHODS = ("width", "frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_values(df, column):
    _check_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    if values.notna().sum() == 0:
        raise ValueError(f"字段 {column} 中没有有效的数值数据。")
    return values


def is_numeric_column(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def iqr_bounds(series):
    """返回 (Q1, Q3, 下界, 上界)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有有效的数值数据，无法计算四分位距。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def iqr_outlier_mask(df, column):
    values = _numeric_values(df, column)
    _, _, low, high = iqr_bounds(values)
    return values.notna() & ((values < low) | (values > high))


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask].copy()


def zscore_outlier_mask(df, column, threshold=DEFAULT_Z_THRESHOLD):
    values = _numeric_values(df, column)
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或样本不足，无法进行Z-score计算。")
    z = (values - values.mean()) / std
    return z.abs() > threshold


def zscore_normalize(df, column, threshold=DEFAULT_Z_THRESHOLD):
    """Z-score 标准化：新增 Z 值列与异常标记列，返回新 DataFrame。"""
    values = _numeric_values(df, column)
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或样本不足，无法进行Z-score标准化。")
    z = (values - values.mean()) / std
    result = df.copy()
    result[f"{column}_Z值"] = z.round(4)
    result[f"{column}_Z异常"] = z.abs() > threshold
    return result


def get_descriptive_stats(df, column):
    """描述统计。

    数值字段：mean, median, std（样本标准差）, range, quartiles（{"25%", "75%"}）。
    分类字段：counts, frequencies, mode（众数列表）, unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 中没有有效的数值数据。")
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

    values = series.dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 中没有有效数据。")
    total = len(values)
    value_counts = values.astype(str).value_counts()
    counts = {str(key): int(count) for key, count in value_counts.items()}
    frequencies = {key: count / total for key, count in counts.items()}
    max_count = max(counts.values())
    mode = [key for key, count in counts.items() if count == max_count]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width 等宽分箱 / frequency 等频分箱。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("分箱方式必须为 width 或 frequency。")
    values = _numeric_values(df, column).dropna()
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = (table["累计频数"] / total).round(4) if total else 0.0
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算字段间相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    for column in columns:
        _check_column(df, column)
    numeric = pd.DataFrame({
        column: pd.to_numeric(df[column], errors="coerce") for column in columns
    })
    return numeric.corr(method=method).round(4)
