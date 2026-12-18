"""行列转换模块：行转列（按关键字段聚合）与列转行（逐行拼接，支持文本标记）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import pandas as pd

TRANSFORM_MODES = ("row_to_column", "column_to_row")
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}


@dataclass
class TransformationConfig:
    """行列转换配置。

    delimiter: 各元素之间的分隔符；
    connector: 中间连接符，插入在前缀与内容之间、内容与后缀之间；
    prefix / suffix: 前缀与后缀文本；
    textMarking: 文本标记（single 单引号 / double 双引号 / none 不标记），仅列转行时生效。
    """

    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    textMarking: str = "none"


def _validate(config: TransformationConfig) -> None:
    if config.mode not in TRANSFORM_MODES:
        raise ValueError("不支持的转换模式。")
    if config.delimiter == "":
        raise ValueError("分隔符不能为空。")
    if config.textMarking not in TEXT_MARKS:
        raise ValueError("不支持的文本标记方式。")


def _to_text(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _mark(text: str, marking: str) -> str:
    quote = TEXT_MARKS[marking]
    return f"{quote}{text}{quote}"


def _wrap(content: str, config: TransformationConfig) -> str:
    return f"{config.prefix}{config.connector}{content}{config.connector}{config.suffix}"


def row_to_column(
    df: pd.DataFrame, key_column: str, value_column: str, config: TransformationConfig
) -> pd.DataFrame:
    """行转列：按关键字段分组，将同组的值字段聚合为一个单元格。"""
    _validate(config)
    if key_column not in df.columns or value_column not in df.columns:
        raise ValueError("关键字段或值字段不存在。")
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    rows: List[dict] = []
    for key, group in work.groupby(key_column, sort=False):
        items = [_to_text(v) for v in group[value_column]]
        content = config.delimiter.join(items)
        rows.append({key_column: key, value_column: _wrap(content, config)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(
    df: pd.DataFrame, columns: List[str], config: TransformationConfig
) -> pd.DataFrame:
    """列转行（逐行模式）：将每一行所选字段的值拼接为一个文本，并按需添加文本标记。"""
    _validate(config)
    if not columns:
        raise ValueError("请至少选择一个字段。")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")
    converted: List[str] = []
    for _, row in df[columns].iterrows():
        items: List[str] = []
        for column in columns:
            value = row[column]
            if pd.isna(value):
                continue
            items.append(_mark(_to_text(value), config.textMarking))
        converted.append(_wrap(config.delimiter.join(items), config))
    return pd.DataFrame(
        {
            "row_no": list(range(1, len(converted) + 1)),
            "converted_text": converted,
        }
    )
