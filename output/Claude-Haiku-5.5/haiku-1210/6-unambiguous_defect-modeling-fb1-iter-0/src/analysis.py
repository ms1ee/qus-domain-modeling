"""统计分析模块：异常值检测、描述性统计、频数分布与相关系数。"""
import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _to_native(value):
    """将 numpy / pandas 标量转换为 Python 原生类型。"""
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value


def is_numeric_column(df, column):
    """判断字段是否为数值型（排除布尔型）。"""
    return is_numeric_dtype(df[column]) and not is_bool_dtype(df[column])


def iqr_bounds(series, k=1.5):
    """计算 IQR 统计量，返回 (Q1, Q3, 下界, 上界)。"""
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return float("nan"), float("nan"), float("nan"), float("nan")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - k * iqr, q3 + k * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _check_column(df, column)
    series = pd.to_numeric(df[column], errors="coerce")
    _, _, lower, upper = iqr_bounds(series)
    if pd.isna(lower):
        return df.iloc[0:0].copy()
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """
    描述性统计。
    数值字段返回键：mean, median, std(样本标准差), range, quartiles({"25%", "75%"})。
    分类字段返回键：counts(频数), frequencies(频率为比率 0~1), mode(单个众数值，并列时取最先出现者), unique_count。
    分类字段的键保留原始取值。
    """
    _check_column(df, column)
    if is_numeric_column(df, column):
        s = pd.to_numeric(df[column], errors="coerce").dropna()
        if s.empty:
            return {
                "mean": float("nan"), "median": float("nan"), "std": float("nan"),
                "range": float("nan"),
                "quartiles": {"25%": float("nan"), "75%": float("nan")},
            }
        q = s.quantile([0.25, 0.75])
        std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": std,
            "range": float(s.max() - s.min()),
            "quartiles": {"25%": float(q.loc[0.25]), "75%": float(q.loc[0.75])},
        }

    s = df[column].dropna()
    total = len(s)
    counts = s.value_counts()
    counts_dict = {}
    frequencies = {}
    for k, v in counts.items():
        key = _to_native(k)
        counts_dict[key] = int(v)
        frequencies[key] = (float(v) / total) if total else 0.0
    modes = s.mode()
    mode_value = _to_native(modes.iloc[0]) if len(modes) else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(s.nunique()),
    }


def frequency_distribution(df, column, method="equal_width", bin_count=10):
    """数值字段频数分布表，支持等宽（equal_width）与等频（equal_frequency）分箱。"""
    _check_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法无效，可选：equal_width 或 equal_frequency。")
    if not isinstance(bin_count, int) or bin_count < 1:
        raise ValueError("分箱数量必须为正整数。")
    s = pd.to_numeric(df[column], errors="coerce").dropna()
    if s.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if method == "equal_width":
        cats = pd.cut(s, bins=bin_count, include_lowest=True)
    else:
        cats = pd.qcut(s, q=bin_count, duplicates="drop")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, freq in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "frequency": int(freq),
            "frequency_rate": (float(freq) / total) if total else 0.0,
        })
    result = pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "frequency", "frequency_rate"])
    result["cumulative_rate"] = result["frequency_rate"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（pearson / spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段计算相关系数。")
    for col in columns:
        _check_column(df, col)
        if not is_numeric_column(df, col):
            raise ValueError(f"字段 {col} 不是数值型，无法计算相关系数。")
    sub = df[list(columns)].apply(pd.to_numeric, errors="coerce")
    return sub.corr(method=method)


def correlation_coefficient(df, col_a, col_b, method="pearson"):
    """计算两个字段的相关系数，返回 {"method": ..., "value": ...}。"""
    matrix = correlation_matrix(df, [col_a, col_b], method)
    return {"method": method, "value": float(matrix.loc[col_a, col_b])}
