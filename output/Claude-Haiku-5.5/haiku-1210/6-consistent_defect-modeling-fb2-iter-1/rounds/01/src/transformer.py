"""行列转换模块：行转列（按聚合键合并）与列转行（逐行合并）。"""
from __future__ import annotations

from typing import List

import pandas as pd

TEXT_MARKING = {"none": ("", ""), "single": ("'", "'"), "double": ('"', '"')}


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str, delimiter: str,
                  connector: str = "", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列：按聚合键分组，将同组的值用 delimiter+connector 连接为一个单元格。
    每个值先加前缀 prefix、后缀 suffix。
    """
    if key_column not in df.columns or value_column not in df.columns:
        raise KeyError("聚合键或值字段不存在。")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    separator = delimiter + connector
    work = df[[key_column, value_column]].dropna(subset=[key_column])
    rows = []
    for key, group in work.groupby(key_column, sort=False):
        items: List[str] = [f"{prefix}{_text(v)}{suffix}"
                            for v in group[value_column] if not pd.isna(v)]
        rows.append({key_column: key, "合并结果": separator.join(items)})
    return pd.DataFrame(rows, columns=[key_column, "合并结果"])


def column_to_row(df: pd.DataFrame, columns, connector: str = "", prefix: str = "",
                  suffix: str = "", text_marking: str = "none") -> pd.DataFrame:
    """列转行（逐行模式）：每行的所选字段值以英文逗号连接为一个字符串。
    text_marking: none / single（单引号）/ double（双引号）。
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    if text_marking not in TEXT_MARKING:
        raise ValueError(f"不支持的文本标记方式：{text_marking}")
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")
    left, right = TEXT_MARKING[text_marking]
    separator = "," + connector
    texts = []
    for row in df[list(columns)].itertuples(index=False, name=None):
        items = [f"{prefix}{left}{_text(v)}{right}{suffix}" for v in row if not pd.isna(v)]
        texts.append(separator.join(items))
    return pd.DataFrame({"行号": range(1, len(texts) + 1), "合并结果": texts})
