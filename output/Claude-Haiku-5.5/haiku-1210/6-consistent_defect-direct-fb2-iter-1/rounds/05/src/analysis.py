"""统计分析模块：描述统计、分布分析、相关系数与异常值检测。"""

import numpy as np
import pandas as pd

CATEGORY_THRESHOLD = 10
CORRELATION_METHODS = ("pearson", "spearman")
BIN_METHODS = ("equal_width", "equal_frequency")
OUTLIER_METHODS = ("iqr", "zscore")
NUMERIC_TEXT_RATIO = 0.8


def _ensure_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _ensure_numeric(df, column):
    _ensure_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def _to_python(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def numeric_view(series):
    """返回数值视图。

    - 数值类型：直接返回。
    - 文本类型：若大部分非空值可转换为数字，则转换为数值序列，无法转换的值视为缺失；
      否则返回 None（视为非数值字段）。
    - 布尔或无有效数据：返回 None。
    """
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    non_null_count = int(series.notna().sum())
    if non_null_count == 0:
        return None
    coerced = pd.to_numeric(series, errors="coerce")
    if coerced.notna().sum() / non_null_count >= NUMERIC_TEXT_RATIO:
        return coerced
    return None


def is_numerical_column(df, column):
    """判断字段是否为数值字段（数值内容且唯一值数量多于 10，缺失值计为一个取值）。"""
    _ensure_column(df, column)
    view = numeric_view(df[column])
    if view is None:
        return False
    return view.nunique(dropna=False) > CATEGORY_THRESHOLD


def get_descriptive_stats(df, column):
    """计算描述性统计。

    数值字段返回 mean、median、std、range、quartiles（含 "25%"、"75%"）；
    分类字段（含文本字段）返回 counts、frequencies、mode、unique_count。
    """
    _ensure_column(df, column)
    series = df[column]
    if is_numerical_column(df, column):
        values = numeric_view(series).dropna().astype(float)
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = int(len(non_null))
    value_counts = non_null.value_counts()
    counts = {_to_python(key): int(value) for key, value in value_counts.items()}
    frequencies = {
        _to_python(key): (int(value) / total if total else 0.0)
        for key, value in value_counts.items()
    }
    mode = _to_python(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def iqr_bounds(series, k=1.5):
    """计算 IQR 异常值边界，返回 (下界, 上界)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return (np.nan, np.nan)
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return (float(q1 - k * iqr), float(q3 + k * iqr))


def zscore_bounds(series, threshold=3.0):
    """计算 Z-score 异常值边界，返回 (下界, 上界)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return (np.nan, np.nan)
    mean = values.mean()
    std = values.std()
    if pd.isna(std):
        return (np.nan, np.nan)
    return (float(mean - threshold * std), float(mean + threshold * std))


def outlier_bounds(series, method="iqr", threshold=3.0):
    """返回异常值检测边界 (下界, 上界)。"""
    if method == "iqr":
        return iqr_bounds(series)
    if method == "zscore":
        return zscore_bounds(series, threshold)
    raise ValueError(f"不支持的异常值检测方法：{method}")


def outlier_mask(series, method="iqr", threshold=3.0):
    """返回布尔序列，True 表示异常值。"""
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    values = pd.to_numeric(series, errors="coerce")
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean = values.mean()
        std = values.std()
        if pd.isna(std) or std == 0:
            return pd.Series(False, index=series.index)
        z_scores = (values - mean) / std
        return (z_scores.abs() > threshold).fillna(False).astype(bool)
    low, high = iqr_bounds(values)
    if pd.isna(low):
        return pd.Series(False, index=series.index)
    return ((values < low) | (values > high)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    _ensure_numeric(df, column)
    mask = outlier_mask(df[column], method="iqr")
    return df.loc[mask].copy()


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """生成数值字段的频数分布表，支持等宽与等频分箱。"""
    _ensure_numeric(df, column)
    if method not in BIN_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = np.cumsum(counts.values)
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total,
        "累计频数": cumulative.astype(int),
        "累计频率": cumulative / total,
    })


def correlation_matrix(df, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric.corr(method=method)
