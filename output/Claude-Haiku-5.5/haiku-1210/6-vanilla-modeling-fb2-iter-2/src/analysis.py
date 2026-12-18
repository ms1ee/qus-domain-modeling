"""统计分析模块：异常值检测、描述性统计、频数分布与相关性分析。"""

import pandas as pd
from pandas.api import types as ptypes

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def require_column(df, column):
    """校验字段存在。"""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def is_numeric_column(series):
    """判断字段是否为数值型（布尔型不视为数值型）。"""
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def require_numeric_column(df, column):
    """校验字段存在且为数值型。"""
    require_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def get_outlier_bounds(df, column):
    """基于 IQR 算法计算异常值下界与上界，返回 (lower, upper)。"""
    require_numeric_column(df, column)
    valid = df[column].dropna()
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def outlier_mask(df, column, lower, upper):
    """返回异常值布尔掩码（小于下界或大于上界，且非缺失）。"""
    series = df[column]
    return series.notna() & ((series < lower) | (series > upper))


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    lower, upper = get_outlier_bounds(df, column)
    return df[outlier_mask(df, column, lower, upper)].copy()


def get_descriptive_stats(df, column) -> dict:
    """计算描述性统计。

    数值字段返回键：mean, median, std, range, quartiles({"25%", "75%"})；
    分类字段返回键：counts, frequencies, mode, unique_count。
    """
    require_column(df, column)
    series = df[column]
    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")

    if is_numeric_column(series):
        quartiles = valid.quantile([0.25, 0.75])
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": std,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    texts = valid.astype(str)
    value_counts = texts.value_counts()
    total_valid = len(texts)
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {str(k): float(v) / total_valid for k, v in value_counts.items()}
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": str(value_counts.index[0]),
        "unique_count": int(texts.nunique()),
    }


def frequency_distribution(df, column, method="width", bins=10) -> pd.DataFrame:
    """生成数值字段频数分布表。method: width（等宽）/ frequency（等频）。"""
    require_numeric_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    valid = df[column].dropna().astype(float)
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")

    if method == "width":
        categories = pd.cut(valid, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(valid, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows)


def correlation_matrix(df, columns=None, method="pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method: pearson / spearman。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns if is_numeric_column(df[c])]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    for col in columns:
        require_numeric_column(df, col)
    return df[columns].astype(float).corr(method=method)


def correlation_between(df, col1, col2, method="pearson") -> float:
    """计算两个数值字段之间的相关系数。"""
    matrix = correlation_matrix(df, [col1, col2], method)
    return float(matrix.iloc[0, 1])
