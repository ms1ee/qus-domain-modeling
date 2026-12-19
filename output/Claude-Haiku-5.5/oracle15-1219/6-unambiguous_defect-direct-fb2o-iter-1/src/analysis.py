"""统计分析模块：描述性统计、异常值检测、Z-score、频数分布与相关系数。"""
import pandas as pd

IQR_MULTIPLIER = 1.5
DEFAULT_Z_THRESHOLD = 3.0


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}。")


def get_numeric_columns(df):
    """返回数值型字段名列表（排除布尔型）。"""
    return [c for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]


def numeric_values(df, column):
    """将字段转换为浮点 Series；无法转换的内容会导致 ValueError。"""
    _check_column(df, column)
    original = df[column]
    if pd.api.types.is_numeric_dtype(original):
        return original.astype(float)
    converted = pd.to_numeric(original, errors="coerce")
    if converted.notna().sum() < original.notna().sum():
        raise ValueError(f"字段 {column} 包含非数值内容，无法进行数值分析。")
    return converted.astype(float)


def get_iqr_bounds(values):
    """计算 IQR 异常值边界，返回 (下界, 上界)。"""
    values = pd.Series(values).dropna()
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - IQR_MULTIPLIER * iqr), float(q3 + IQR_MULTIPLIER * iqr)


def get_outlier_bounds(df, column, method="iqr", threshold=DEFAULT_Z_THRESHOLD):
    """返回异常值判定边界 (下界, 上界)。method 为 iqr 或 zscore。"""
    values = numeric_values(df, column).dropna()
    if method == "iqr":
        return get_iqr_bounds(values)
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        if len(values) < 2:
            return float("nan"), float("nan")
        mean = float(values.mean())
        std = float(values.std(ddof=1))
        if pd.isna(std):
            return float("nan"), float("nan")
        if std == 0:
            return mean, mean
        return mean - threshold * std, mean + threshold * std
    raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")


def outlier_mask(df, column, method="iqr", threshold=DEFAULT_Z_THRESHOLD):
    """返回与 df 索引对齐的布尔掩码，True 表示异常值。"""
    values = numeric_values(df, column)
    lower, upper = get_outlier_bounds(df, column, method, threshold)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """基于 IQR 算法检测数值字段异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column, "iqr")
    return df[mask.to_numpy()].copy()


def detect_outliers_zscore(df, column, threshold=DEFAULT_Z_THRESHOLD):
    """基于 Z-score 检测异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column, "zscore", threshold)
    return df[mask.to_numpy()].copy()


def zscore_normalize(df, column):
    """Z-score 标准化：(x - 均值) / 样本标准差，返回 Series。"""
    values = numeric_values(df, column)
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std):
        return pd.Series(float("nan"), index=values.index, name=column)
    if std == 0:
        return pd.Series(0.0, index=values.index, name=column)
    return (values - mean) / std


def get_descriptive_stats(df, column):
    """描述性统计。

    数值型返回键：mean、median、std（样本标准差，ddof=1）、range（极差）、
    quartiles（{"25%": ..., "75%": ...}）。
    分类型返回键：counts（{取值: 频数}）、frequencies（{取值: 频率，0~1}）、
    mode（唯一众数时为该值，存在并列众数时为列表）、unique_count（唯一值个数）。
    """
    _check_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            return {"mean": None, "median": None, "std": None, "range": None,
                    "quartiles": {"25%": None, "75%": None}}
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
    non_null = series.dropna()
    total = len(non_null)
    counts = {k: int(v) for k, v in non_null.value_counts().items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    modes = non_null.mode().tolist()
    mode = modes[0] if len(modes) == 1 else modes
    unique_count = int(non_null.nunique())
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": unique_count,
    }


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """数值字段频数分布表。method：equal_width（等宽）或 equal_frequency（等频）。"""
    values = numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有可用于分箱的数值。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法仅支持 equal_width 或 equal_frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(v) for v in counts.values],
    })
    table["频率"] = table["频数"] / total if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    table["累计频率"] = table["累计频数"] / total if total else 0.0
    return table


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段间的相关系数矩阵，method 为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = get_numeric_columns(df)
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    for col in columns:
        _check_column(df, col)
    numeric = pd.DataFrame({c: numeric_values(df, c).to_numpy() for c in columns})
    return numeric.corr(method=method)
