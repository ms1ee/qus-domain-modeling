"""统计分析模块：异常值检测、Z-score 标准化、描述性统计、频数分布与相关性分析。"""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

OUTLIER_FLAG_SUFFIX = "_异常标记"
OUTLIER_ACTIONS = ("mark", "clip", "nan", "median")


def _require_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _require_numeric(df, column):
    _require_column(df, column)
    if not ptypes.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法进行该分析。")


def iqr_bounds(df, column):
    """返回 IQR 方法的异常值边界 (下限, 上限)。"""
    _require_numeric(df, column)
    valid = df[column].dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _outlier_mask(df, column):
    lower, upper = iqr_bounds(df, column)
    series = df[column]
    return ((series < lower) | (series > upper)).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    mask = _outlier_mask(df, column)
    return df[mask].copy()


def handle_outliers(df, column, action):
    """异常值处理。

    action: mark(新增异常标记列) / clip(截断到 IQR 边界) /
            nan(替换为缺失值) / median(替换为中位数)
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    lower, upper = iqr_bounds(df, column)
    mask = _outlier_mask(df, column)
    result = df.copy()
    if action == "mark":
        result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = mask.values
    elif action == "clip":
        result[column] = df[column].clip(lower=lower, upper=upper)
    elif action == "nan":
        result.loc[mask, column] = np.nan
    else:
        result.loc[mask, column] = df[column].median()
    return result


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化：(x - 均值) / 标准差，结果写入新字段。标准差为 0 时结果全部为 0。"""
    _require_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    target = new_column if new_column else f"{column}_zscore"
    result = df.copy()
    if pd.isna(std) or std == 0:
        zscore = series * 0.0
    else:
        zscore = (series - mean) / std
    result[target] = zscore
    return result


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回键：mean, median, std, range, quartiles({"25%", "75%"})。
    分类字段返回键：counts, frequencies, mode, unique_count。
    """
    _require_column(df, column)
    series = df[column]
    if ptypes.is_numeric_dtype(series):
        valid = series.dropna()
        if valid.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": float(valid.std()) if len(valid) > 1 else 0.0,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }

    valid = series.dropna().astype(str)
    value_counts = valid.value_counts()
    total = int(value_counts.sum())
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {str(k): (float(v) / total if total else 0.0)
                   for k, v in value_counts.items()}
    mode = str(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表。method: width(等宽分箱) / frequency(等频分箱)。"""
    _require_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，可选：width / frequency。")
    counts = categories.value_counts(sort=False)
    total = len(series)
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率(%)"] = (table["频数"] / total * 100).round(2)
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method: pearson / spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，可选：pearson / spearman。")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    for col in columns:
        _require_numeric(df, col)
    return df[list(columns)].corr(method=method)
