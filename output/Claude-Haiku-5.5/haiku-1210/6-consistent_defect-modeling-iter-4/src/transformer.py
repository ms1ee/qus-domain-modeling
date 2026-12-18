"""行列转换：行转列（按关键字段聚合）与列转行（逐行合并，固定逗号分隔）。"""
from __future__ import annotations

import pandas as pd

from src.utils import to_text

TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
COLUMN_TO_ROW_DELIMITER = ","


def _wrap_item(value, prefix: str, suffix: str, mark_open: str = "", mark_close: str = "") -> str:
    text = to_text(value)
    if text == "":
        return ""
    return f"{prefix}{mark_open}{text}{mark_close}{suffix}"


def row_to_column(df: pd.DataFrame, key_column: str, value_columns: list[str],
                  delimiter: str = ",", connector: str = "", prefix: str = "",
                  suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合关键字段分组，将每组的值字段合并为一个单元格。

    单元格内各项为 前缀+值+后缀，项与项之间为“连接符+分隔符”。
    """
    if key_column not in df.columns:
        raise ValueError(f"聚合关键字段不存在：{key_column}")
    if not value_columns:
        raise ValueError("请至少选择一个值字段。")
    for col in value_columns:
        if col not in df.columns:
            raise ValueError(f"值字段不存在：{col}")
        if col == key_column:
            raise ValueError("值字段不能与聚合关键字段相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    separator = f"{connector}{delimiter}"
    records = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        row = {key_column: key}
        for col in value_columns:
            items = [_wrap_item(v, prefix, suffix) for v in group[col]]
            row[col] = separator.join(item for item in items if item)
        records.append(row)
    return pd.DataFrame(records, columns=[key_column] + list(value_columns))


def column_to_row(df: pd.DataFrame, columns: list[str], connector: str = "",
                  prefix: str = "", suffix: str = "", text_marking: str = "none") -> pd.DataFrame:
    """列转行（逐行模式）：每行选定列的值合并为一个字符串，分隔符固定为逗号。

    text_marking: none（无标记）、single（单引号）、double（双引号）。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for col in columns:
        if col not in df.columns:
            raise ValueError(f"字段不存在：{col}")
    if text_marking not in TEXT_MARKS:
        raise ValueError("文本标记方式无效。")
    mark_open, mark_close = TEXT_MARKS[text_marking]
    separator = f"{connector}{COLUMN_TO_ROW_DELIMITER}"
    lines = []
    for _, row in df[columns].iterrows():
        items = [_wrap_item(row[c], prefix, suffix, mark_open, mark_close) for c in columns]
        lines.append(separator.join(items))
    return pd.DataFrame({"行合并结果": lines})
