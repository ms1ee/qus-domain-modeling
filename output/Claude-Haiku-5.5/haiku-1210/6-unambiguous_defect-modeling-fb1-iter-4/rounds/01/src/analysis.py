"""异常值检测、描述性统计、数据分布与相关性分析模块。"""
from dataclasses import dataclass

import pandas as pd
from pandas.api import types as ptypes

CORRELATION_METHODS = ("pearson", "spearman")
FREQUENCY_METHODS = ("width", "frequency")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "remove", "cap", "median")


@dataclass
class CorrelationResult:
    """相关系数结果。"""
    method: str
    coefficient: float


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _numeric_series(df, column):
    """取出数值型字段（保留缺失值，索引与原表一致）。"""
    _require_column(df, column)
    series = df[column]
    if ptypes.is_bool_dtype(series) or not ptypes.is_numeric_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段")
    return series.astype(float)


def iqr_bounds(values, k=1.5):
    """计算 IQR 上下界。"""
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def iqr_outlier_mask(df, column, k=1.5):
    """IQR 异常值布尔掩码。"""
    values = _numeric_series(df, column)
    low, high = iqr_bounds(values.dropna(), k)
    mask = (values < low) | (values > high)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常记录所在行。"""
    mask = iqr_outlier_mask(df, column)
    return df[mask]


def zscore_normalize(df, column):
    """Z-score 标准化：新增 {字段}_zscore 列，返回新 DataFrame。"""
    values = _numeric_series(df, column)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或无有效数据，无法进行Z-score标准化")
    result = df.copy()
    result[f"{column}_zscore"] = (values - mean) / std
    return result


def zscore_outlier_mask(df, column, threshold=3.0):
    """Z-score 异常值布尔掩码（|z| > threshold）。"""
    values = _numeric_series(df, column)
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(False, index=df.index)
    z = (values - values.mean()) / std
    return (z.abs() > threshold).fillna(False).astype(bool)


def handle_outliers(df, column, method="iqr", threshold=1.5, action="mark"):
    """异常值处理：mark 标记 / remove 删除 / cap 截断至边界 / median 替换为中位数。

    返回 (处理后的 DataFrame, 异常值数量)。
    """
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常检测方法：{method}")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常处理方式：{action}")
    values = _numeric_series(df, column)
    clean = values.dropna()
    if clean.empty:
        raise ValueError("字段没有有效数值")
    if method == "iqr":
        low, high = iqr_bounds(clean, threshold)
        mask = (values < low) | (values > high)
    else:
        if threshold <= 0:
            raise ValueError("Z-score阈值必须大于0")
        std = clean.std(ddof=0)
        mean = clean.mean()
        if pd.isna(std) or std == 0:
            raise ValueError("字段标准差为0，无法进行Z-score异常检测")
        low, high = mean - threshold * std, mean + threshold * std
        mask = ((values - mean) / std).abs() > threshold
    mask = mask.fillna(False).astype(bool)
    count = int(mask.sum())

    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask
    elif action == "remove":
        result = result.loc[~mask].reset_index(drop=True)
    elif action == "cap":
        result[column] = values.clip(lower=low, upper=high)
    else:  # median
        median = values[~mask].median()
        result[column] = values.where(~mask, median)
    return result, count


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles；
    分类字段返回 counts/frequencies/mode/unique_count。
    mode 为字符串：多个众数时以 ", " 连接。
    """
    _require_column(df, column)
    series = df[column]
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("字段没有有效数值")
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
    value_counts = non_null.value_counts()
    counts = {k: int(v) for k, v in value_counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts.items()}
    if total:
        top = value_counts.max()
        mode = ", ".join(str(k) for k, v in value_counts.items() if v == top)
    else:
        mode = ""
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(value_counts.size),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """数值字段频数分布表（等宽或等频分箱）。"""
    if method not in FREQUENCY_METHODS:
        raise ValueError(f"不支持的分箱方法：{method}")
    if bins < 1:
        raise ValueError("分箱数必须为正整数")
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("字段没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(values)
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率"] = result["频数"] / total
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson"):
    """多个数值字段的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段")
    data = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return data.corr(method=method)


def correlation_between(df, column_a, column_b, method="pearson"):
    """两个数值字段之间的相关系数，返回 CorrelationResult。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段")
    pair = pd.DataFrame({
        column_a: _numeric_series(df, column_a),
        column_b: _numeric_series(df, column_b),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足3个，无法计算相关系数")
    coefficient = pair[column_a].corr(pair[column_b], method=method)
    if pd.isna(coefficient):
        raise ValueError("相关系数无法计算（字段可能为常数）")
    return CorrelationResult(method=method, coefficient=float(coefficient))
