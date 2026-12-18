"""行列转换模块：行转列（分组聚合）与列转行（逐行模式，支持文本标记）。"""
from __future__ import annotations

from typing import Any, List

import pandas as pd

MARKS = {"single": "'", "double": '"', "none": ""}
RESULT_COLUMN = "合并结果"
ROW_COLUMN = "行结果"


def _to_text(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = ": ",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按关键字段分组，将值字段汇总为一个单元格。

    结果格式：关键字 + connector + (prefix+值+suffix 以 delimiter 连接)。
    """
    for c in (key_column, value_column):
        if c not in df.columns:
            raise KeyError(f"字段 '{c}' 不存在。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    sub = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    rows: List[str] = []
    for key, group in sub.groupby(key_column, sort=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_column]]
        rows.append(f"{_to_text(key)}{connector}{delimiter.join(items)}")
    return pd.DataFrame({RESULT_COLUMN: rows}, columns=[RESULT_COLUMN])


def column_to_row(df: pd.DataFrame, column: str, text_mark: str = "none",
                  prefix: str = "", suffix: str = "", delimiter: str = ",",
                  joined: bool = False) -> pd.DataFrame:
    """列转行（逐行模式）：每个值输出为一行，可添加文本标记、前后缀。

    joined=True 时将所有行以 delimiter 合并为单个文本（仅返回一行）。
    """
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    if text_mark not in MARKS:
        raise ValueError(f"不支持的文本标记方式：{text_mark}")
    mark = MARKS[text_mark]
    values = df[column].dropna().tolist()
    items = [f"{prefix}{mark}{_to_text(v)}{mark}{suffix}" for v in values]
    if joined:
        return pd.DataFrame({ROW_COLUMN: [delimiter.join(items)]}, columns=[ROW_COLUMN])
    return pd.DataFrame({ROW_COLUMN: items}, columns=[ROW_COLUMN])
