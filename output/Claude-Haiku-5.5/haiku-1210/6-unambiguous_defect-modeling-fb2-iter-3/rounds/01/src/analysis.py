"""统计分析：异常值检测、Z-score 标准化、描述性统计、分布与相关性。"""
import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _numeric_series(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series


def iqr_bounds(series):
    """返回 (Q1, Q3, 下界, 上界)，下界/上界按 1.5 倍 IQR 计算。"""
    clean = series.dropna().astype(float)
    q1 = float(clean.quantile(0.25)) if not clean.empty else float("nan")
    q3 = float(clean.quantile(0.75)) if not clean.empty else float("nan")
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别异常值，返回异常值所在的行。"""
    series = _numeric_series(df, column)
    _, _, low, high = iqr_bounds(series)
    mask = ((series < low) | (series > high)).fillna(False).astype(bool)
    return df[mask]


def _zscore_stats(series):
    clean = series.dropna().astype(float)
    mean = float(clean.mean()) if not clean.empty else float("nan")
    std = float(clean.std(ddof=1)) if len(clean) > 1 else float("nan")
    return mean, std


def _outlier_mask_and_bounds(series, method, threshold):
    if method == "iqr":
        _, _, low, high = iqr_bounds(series)
    elif method == "zscore":
        mean, std = _zscore_stats(series)
        if not std or np.isnan(std):
            low, high = -np.inf, np.inf
        else:
            low = mean - threshold * std
            high = mean + threshold * std
    else:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    mask = ((series < low) | (series > high)).fillna(False).astype(bool)
    return mask, low, high


def zscore_outlier_mask(df, column, threshold=3.0):
    """Z-score 超出阈值（|z| > threshold）的布尔掩码。"""
    series = _numeric_series(df, column)
    mask, _, _ = _outlier_mask_and_bounds(series, "zscore", threshold)
    return mask


def zscore_normalize(df, column, new_column=None) -> pd.DataFrame:
    """Z-score 标准化：(x - 均值) / 样本标准差，结果写入新列。"""
    series = _numeric_series(df, column)
    mean, std = _zscore_stats(series)
    result = df.copy()
    target = new_column or f"{column}_zscore"
    if not std or np.isnan(std):
        result[target] = series.astype(float) * 0.0
    else:
        result[target] = (series.astype(float) - mean) / std
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0) -> pd.DataFrame:
    """异常值处理。

    method: iqr / zscore
    action: mark 新增 '<字段>_是否异常' 标记列；replace 将异常值替换为边界值。
    """
    series = _numeric_series(df, column)
    mask, low, high = _outlier_mask_and_bounds(series, method, threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_是否异常"] = mask
    elif action == "replace":
        result[column] = series.astype(float).clip(lower=low, upper=high)
    else:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    return result


def get_descriptive_stats(df, column) -> dict:
    """描述性统计。

    数值字段返回: mean, median, std(样本标准差), range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies(频率比例), mode(众数，多个众数时以逗号分隔的字符串),
                  unique_count(唯一值数量)
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError("该字段没有有效数据。")
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }
    clean = series.dropna().astype(str)
    if clean.empty:
        raise ValueError("该字段没有有效数据。")
    total = len(clean)
    counts = clean.value_counts()
    max_count = counts.max()
    modes = [str(v) for v in counts[counts == max_count].index.tolist()]
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": ", ".join(modes),
        "unique_count": int(clean.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bins=10) -> pd.DataFrame:
    """数值字段频数分布表。method: equal_width(等宽) / equal_frequency(等频)。"""
    if bins < 1:
        raise ValueError("分箱数必须大于 0。")
    series = _numeric_series(df, column).dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效数据。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方法：{method}")
    counts = categories.value_counts(sort=False)
    intervals = list(counts.index)
    table = pd.DataFrame({
        "区间下限": [float(i.left) for i in intervals],
        "区间上限": [float(i.right) for i in intervals],
        "频数": [int(c) for c in counts.values],
    })
    total = table["频数"].sum()
    table["频率"] = table["频数"] / total if total else 0.0
    return table


def correlation(df, columns, method="pearson") -> pd.DataFrame:
    """数值字段之间的相关系数矩阵。method: pearson / spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段计算相关系数。")
    for column in columns:
        _numeric_series(df, column)
    return df[list(columns)].corr(method=method)


def correlation_coefficient(df, column_a, column_b, method="pearson") -> float:
    """两个数值字段的相关系数。"""
    matrix = correlation(df, [column_a, column_b], method)
    return float(matrix.loc[column_a, column_b])
