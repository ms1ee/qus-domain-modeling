"""统计分析模块：描述统计、IQR 异常检测、频数分布与相关系数。"""

import numpy as np
import pandas as pd


def _check_numeric(df, column):
    """校验字段存在且为数值型。"""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(series):
    """计算 IQR 异常值上下边界，返回 (lower, upper)。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法计算 IQR 边界。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段中的异常值，返回异常值所在的行。"""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    values = df[column]
    mask = (values < lower) | (values > upper)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """
    计算描述性统计量。
    数值型返回：mean, median, std, range, quartiles({"25%", "75%"})
    分类型返回：counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    series = df[column].dropna()

    if pd.api.types.is_numeric_dtype(series):
        return {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "std": float(series.std()),
            "range": float(series.max() - series.min()),
            "quartiles": {
                "25%": float(series.quantile(0.25)),
                "75%": float(series.quantile(0.75)),
            },
        }

    total = len(series)
    value_counts = series.value_counts()
    counts = {_native(k): int(v) for k, v in value_counts.items()}
    frequencies = {
        _native(k): (float(v) / total if total else 0.0)
        for k, v in value_counts.items()
    }
    mode_values = series.mode()
    mode = _native(mode_values.iloc[0]) if not mode_values.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(series.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """
    数值字段频数分布表。
    method: "width" 等宽分箱；"freq" 等频分箱。
    """
    _check_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    series = df[column].dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")

    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "freq":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("不支持的分箱方式。")

    counts = categories.value_counts().sort_index()
    total = int(counts.sum())
    frequency_counts = counts.to_numpy().astype(int)

    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": frequency_counts,
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = (result["累计频数"] / total).round(4) if total else 0.0
    return result


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法只能是 pearson 或 spearman。")
    if columns:
        for column in columns:
            _check_numeric(df, column)
        numeric = df[list(columns)]
    else:
        numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数。")
    return numeric.corr(method=method).round(4)
