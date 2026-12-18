"""分析模块内部使用的通用校验函数。"""
from pandas.api import types as ptypes


def is_numeric_column(series):
    """判断序列是否为数值类型（布尔类型不视为数值）。"""
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def ensure_column(df, column):
    """确保字段存在，否则抛出 ValueError。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return column


def ensure_numeric_column(df, column):
    """确保字段存在且为数值类型。"""
    ensure_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值类型。")
    return column
