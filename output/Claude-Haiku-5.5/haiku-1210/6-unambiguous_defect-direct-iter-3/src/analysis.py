"""统计分析模块：异常值检测、描述性统计、频数分布与相关系数。"""
import math

import numpy as np
import pandas as pd

IQR_MULTIPLIER = 1.5
ZSCORE_THRESHOLD = 3.0


def _ensure_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numerical_series(series):
    """判断序列是否为数值型（布尔型除外）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def iqr_bounds(series, multiplier=IQR_MULTIPLIER):
    """返回IQR方法的下界与上界。"""
    values = series.dropna().astype(float)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def zscore_bounds(series, threshold=ZSCORE_THRESHOLD):
    """返回Z-score方法的下界与上界（均值 ± threshold × 样本标准差）。"""
    values = series.dropna().astype(float)
    if len(values) < 2:
        return np.nan, np.nan
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if not (std > 0):
        return np.nan, np.nan
    return mean - threshold * std, mean + threshold * std


def zscore_normalize_series(series):
    """Z-score标准化：(x - 均值) / 样本标准差。"""
    values = series.astype(float)
    clean = values.dropna()
    if len(clean) < 2:
        raise ValueError("有效数据不足，无法进行Z-score标准化")
    std = float(clean.std(ddof=1))
    if not (std > 0):
        raise ValueError("字段标准差为0，无法进行Z-score标准化")
    return (values - float(clean.mean())) / std


def outlier_mask(series, lower, upper):
    """根据上下界生成布尔型异常值掩码。"""
    values = series.astype(float)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用IQR算法识别数值字段异常值，返回异常值所在的行。"""
    _ensure_column(df, column)
    if not is_numerical_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法执行IQR异常检测")
    lower, upper = iqr_bounds(df[column])
    mask = outlier_mask(df[column], lower, upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值型返回键：mean, median, std, range, quartiles({"25%", "75%"})。
    分类型返回键：counts, frequencies, mode(列表), unique_count。
    """
    _ensure_column(df, column)
    series = df[column]
    if is_numerical_series(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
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
    total = len(values)
    if total == 0:
        raise ValueError(f"字段 {column} 没有有效取值")
    value_counts = values.astype(str).value_counts()
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: v / total for k, v in counts.items()}
    max_count = max(counts.values())
    modes = [k for k, v in counts.items() if v == max_count]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": modes,
        "unique_count": len(counts),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method 为 width（等宽）或 frequency（等频）。"""
    _ensure_column(df, column)
    if not is_numerical_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法生成频数分布")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total,
        "累计频数": cumulative.values.astype(int),
        "累计频率": cumulative.values / total,
    })


def correlation_matrix(df, columns=None, method="pearson"):
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman")
    if columns is None:
        columns = [c for c in df.columns if is_numerical_series(df[c])]
    else:
        for col in columns:
            _ensure_column(df, col)
            if not is_numerical_series(df[col]):
                raise ValueError(f"字段 {col} 不是数值型字段")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值型字段才能计算相关系数")
    return df[list(columns)].astype(float).corr(method=method)
