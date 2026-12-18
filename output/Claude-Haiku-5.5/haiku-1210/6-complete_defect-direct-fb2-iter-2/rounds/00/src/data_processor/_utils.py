"""数据处理子包内部使用的字段校验函数。"""
from src.analysis._common import ensure_column, ensure_numeric_column


def ensure_columns(df, columns):
    """确保所有字段存在，返回字段列表。"""
    if not isinstance(columns, (list, tuple)):
        columns = [columns]
    columns = list(columns)
    if not columns:
        raise ValueError("请至少指定一个字段。")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))
    return columns


def ensure_numeric_columns(df, columns):
    """确保所有字段存在且为数值类型，返回字段列表。"""
    columns = ensure_columns(df, columns)
    for c in columns:
        ensure_numeric_column(df, c)
    return columns


__all__ = ["ensure_columns", "ensure_numeric_columns", "ensure_column"]
