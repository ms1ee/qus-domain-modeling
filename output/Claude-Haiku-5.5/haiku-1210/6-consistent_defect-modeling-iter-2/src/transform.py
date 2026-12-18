"""数据格式转换模块：行转列与列转行。"""
from __future__ import annotations

import pandas as pd

TEXT_MARKS = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}
COLUMN_TO_ROW_DELIMITER = ","
DEFAULT_OUTPUT_COLUMN = "行合并结果"


def _join_items(items, delimiter: str, connector: str, prefix: str, suffix: str) -> str:
    """相邻元素之间使用 分隔符+连接符 连接，并在首尾添加前缀与后缀。"""
    separator = delimiter + connector
    return f"{prefix}{separator.join(items)}{suffix}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组，将每组的值字段合并为一个字符串。"""
    if key_column not in df.columns:
        raise KeyError(f"字段不存在：{key_column}")
    if value_column not in df.columns:
        raise KeyError(f"字段不存在：{value_column}")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")

    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=True):
        items = [str(v) for v in group[value_column].dropna().tolist()]
        rows.append({
            key_column: key,
            value_column: _join_items(items, delimiter, connector, prefix, suffix),
        })
    if not rows:
        raise ValueError("没有可转换的数据。")
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, columns, connector: str = "",
                  prefix: str = "", suffix: str = "", text_mark: str = "none",
                  output_column: str = DEFAULT_OUTPUT_COLUMN) -> pd.DataFrame:
    """列转行（逐行模式）：每行的所选字段以逗号连接为一个字符串。

    分隔符固定为逗号；text_mark 可选 none（无标记）、single（单引号）、double（双引号）。
    """
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效，可选：none、single、double。")
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        if column not in df.columns:
            raise KeyError(f"字段不存在：{column}")

    left, right = TEXT_MARKS[text_mark]
    results = []
    for row in df[list(columns)].itertuples(index=False, name=None):
        items = [f"{left}{v}{right}" for v in row if not pd.isna(v)]
        results.append(_join_items(items, COLUMN_TO_ROW_DELIMITER, connector, prefix, suffix))
    return pd.DataFrame({output_column: results})
