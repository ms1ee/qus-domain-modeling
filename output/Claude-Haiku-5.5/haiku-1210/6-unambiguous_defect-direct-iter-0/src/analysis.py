"""统计分析模块：异常值检测（IQR / Z-score）、描述性统计、频数分布与相关性分析。"""

import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
FREQUENCY_METHODS = ("width", "frequency")
NUMERIC_RATIO_THRESHOLD = 0.95


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")


def is_numeric_column(series):
    """判断序列是否为数值型（数值 dtype，或大部分可转换为数值的文本）。"""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().mean() >= NUMERIC_RATIO_THRESHOLD)


def to_numeric_series(series):
    """将序列转换为 float 类型数值序列；非数值型则抛出 ValueError。"""
    if not is_numeric_column(series):
        raise ValueError(f"字段 '{series.name}' 不是数值型字段")
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    return pd.to_numeric(series, errors="coerce").astype(float)


def iqr_bounds(series, k=1.5):
    """计算 IQR 异常值边界，返回 (下界, 上界)。"""
    values = to_numeric_series(series).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算边界")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def iqr_outlier_mask(series, k=1.5):
    """返回 IQR 异常值布尔掩码。"""
    s = to_numeric_series(series)
    low, high = iqr_bounds(s, k)
    mask = (s < low) | (s > high)
    return mask.fillna(False).astype(bool)


def zscore_series(series):
    """计算 Z-score 标准化值（样本标准差）。标准差为 0 时返回全 0。"""
    s = to_numeric_series(series)
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=s.index).where(s.notna())
    return (s - mean) / std


def zscore_outlier_mask(series, threshold=3.0):
    """返回 Z-score 异常值布尔掩码（|z| > threshold）。"""
    z = zscore_series(series)
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_iqr(df, column, k=1.5):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _check_column(df, column)
    mask = iqr_outlier_mask(df[column], k)
    return df[mask.values].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    """使用 Z-score 算法识别异常值，返回异常值所在的行。"""
    _check_column(df, column)
    mask = zscore_outlier_mask(df[column], threshold)
    return df[mask.values].copy()


def get_descriptive_stats(df, column):
    """计算字段描述性统计。

    数值字段返回键：mean, median, std(样本标准差), range, quartiles({"25%","75%"})
    分类字段返回键：counts, frequencies(比率), mode(众数列表), unique_count
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = to_numeric_series(series).dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值，无法计算统计量")
        n = len(values)
        std = float(values.std(ddof=1)) if n > 1 else 0.0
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

    non_null = series.dropna()
    if non_null.empty:
        raise ValueError("该字段没有有效数据，无法计算统计量")
    counts_series = non_null.value_counts()
    total = int(len(non_null))
    counts = {str(k): int(v) for k, v in counts_series.items()}
    frequencies = {str(k): float(v) / total for k, v in counts_series.items()}
    mode = [str(v) for v in non_null.mode().tolist()]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """生成数值字段频数分布表，method: width(等宽) / frequency(等频)。"""
    _check_column(df, column)
    if method not in FREQUENCY_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 1:
        raise ValueError("分箱数必须为正整数")
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(len(values))
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(c) for c in counts.values],
    })
    table["频率"] = table["频数"] / total
    table["累计频率"] = table["频率"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method: pearson / spearman。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要选择 2 个数值字段")
    data = {}
    for col in columns:
        _check_column(df, col)
        data[col] = to_numeric_series(df[col])
    return pd.DataFrame(data).corr(method=method)
