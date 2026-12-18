"""统计分析模块：描述性统计、频数分布、相关系数与 IQR 异常值检测。"""

import numpy as np
import pandas as pd

try:
    from .data_loader import DATE, NUMERICAL, TEXT, infer_column_type, to_numeric_series
except ImportError:  # 作为顶层模块导入时（src 位于 sys.path 中）
    from data_loader import DATE, NUMERICAL, TEXT, infer_column_type, to_numeric_series

CATEGORICAL_THRESHOLD = 10
NUMERICAL_FIELD = "numerical"
CATEGORICAL_FIELD = "categorical"


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def classify_field(series):
    """字段分类：'numerical'（数值，唯一值>10）、'categorical'（分类，数值且唯一值<=10）、
    'text'（文本）、'date'（日期）。文本字段不视为分类字段。"""
    field_type = infer_column_type(series)
    if field_type == NUMERICAL:
        distinct = to_numeric_series(series).dropna().nunique()
        return NUMERICAL_FIELD if distinct > CATEGORICAL_THRESHOLD else CATEGORICAL_FIELD
    return field_type


def get_numerical_columns(df):
    """返回被识别为数值字段（唯一值>10）的列名列表。"""
    return [c for c in df.columns if classify_field(df[c]) == NUMERICAL_FIELD]


def iqr_bounds(series):
    """计算 IQR 方法的下界与上界（Q1 - 1.5*IQR，Q3 + 1.5*IQR）。"""
    values = series.dropna()
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _check_column(df, column)
    if infer_column_type(df[column]) != NUMERICAL:
        raise ValueError(f"字段 {column} 不是数值字段，无法进行 IQR 异常值检测")
    values = to_numeric_series(df[column])
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df.loc[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles（{"25%", "75%"}）
    分类字段返回：counts, frequencies, mode, unique_count
    文本/日期字段返回：unique_count, mode
    """
    _check_column(df, column)
    kind = classify_field(df[column])

    if kind == NUMERICAL_FIELD:
        values = to_numeric_series(df[column]).dropna()
        quartiles = values.quantile([0.25, 0.75])
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()),
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    if kind == CATEGORICAL_FIELD:
        values = to_numeric_series(df[column]).dropna()
        total = len(values)
        counts = values.value_counts()
        return {
            "counts": {_py(k): int(v) for k, v in counts.items()},
            "frequencies": {_py(k): (int(v) / total if total else 0.0) for k, v in counts.items()},
            "mode": _py(counts.index[0]) if len(counts) else None,
            "unique_count": int(values.nunique()),
        }

    values = df[column].dropna()
    counts = values.value_counts()
    return {
        "unique_count": int(values.nunique()),
        "mode": _py(counts.index[0]) if len(counts) else None,
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，method: 'width'（等宽）或 'frequency'（等频）。"""
    _check_column(df, column)
    if infer_column_type(df[column]) != NUMERICAL:
        raise ValueError(f"字段 {column} 不是数值字段，无法生成频数分布")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分组数必须为正整数")
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")

    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，可选：width、frequency")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequency_counts = counts.values.astype(int)
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": frequency_counts,
    })
    result["频率"] = (result["频数"] / total).round(4) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    result["累计频率"] = result["频率"].cumsum().round(4)
    return result


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵，method 取 'pearson' 或 'spearman'。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，可选：pearson、spearman")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    for column in columns:
        _check_column(df, column)
        if infer_column_type(df[column]) != NUMERICAL:
            raise ValueError(f"字段 {column} 不是数值字段")
    data = pd.DataFrame({c: to_numeric_series(df[c]) for c in columns})
    return data.corr(method=method)
