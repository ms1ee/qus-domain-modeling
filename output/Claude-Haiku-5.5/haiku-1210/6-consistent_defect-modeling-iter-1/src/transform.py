"""Row-column transformation module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

ROW_TO_COLUMN = "row_to_column"
COLUMN_TO_ROW = "column_to_row"
TRANSFORM_MODES = (ROW_TO_COLUMN, COLUMN_TO_ROW)
TEXT_MARKING_MODES = ("none", "single", "double")
COLUMN_TO_ROW_DELIMITER = ","
AGGREGATED_COLUMN = "合并结果"
ROW_RESULT_COLUMN = "逐行结果"
ROW_NUMBER_COLUMN = "行号"

_MARK_CHARS = {"none": "", "single": "'", "double": '"'}


@dataclass
class TransformationConfig:
    """Transformation settings.

    Connector placement: an item is followed by the connector and then the delimiter,
    e.g. items a, b with connector ";" and delimiter "," give "a;,b".
    """
    mode: str = ROW_TO_COLUMN
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"
    aggregation_key: str | None = None
    value_column: str | None = None


def _text_of(value: Any) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _mark(text: str, marking: str) -> str:
    quote = _MARK_CHARS[marking]
    if not quote:
        return text
    return quote + text.replace(quote, quote * 2) + quote


def _wrap(text: str, prefix: str, suffix: str) -> str:
    return f"{prefix}{text}{suffix}"


def _join(items: list[str], delimiter: str, connector: str) -> str:
    parts: list[str] = []
    for index, item in enumerate(items):
        parts.append(item)
        if index < len(items) - 1:
            parts.append(connector + delimiter)
    return "".join(parts)


def row_to_column(df: pd.DataFrame, key_column: Any, value_column: Any,
                  config: TransformationConfig) -> pd.DataFrame:
    """Aggregate value_column per key_column into one row per key (values joined by delimiter)."""
    if key_column not in df.columns:
        raise KeyError(f"字段不存在：{key_column}")
    if value_column not in df.columns:
        raise KeyError(f"字段不存在：{value_column}")
    if key_column == value_column:
        raise ValueError("聚合关键字段与值字段不能相同。")
    if config.delimiter == "":
        raise ValueError("分隔符不能为空。")

    rows: list[dict[str, Any]] = []
    grouped = df[[key_column, value_column]].groupby(key_column, sort=False, dropna=False)
    for key, group in grouped:
        items = [
            _wrap(_text_of(value), config.prefix, config.suffix)
            for value in group[value_column]
            if not pd.isna(value)
        ]
        rows.append({
            key_column: key,
            AGGREGATED_COLUMN: _join(items, config.delimiter, config.connector),
        })
    return pd.DataFrame(rows, columns=[key_column, AGGREGATED_COLUMN])


def column_to_row(df: pd.DataFrame, columns: list[Any], config: TransformationConfig) -> pd.DataFrame:
    """Row-by-row mode: each record's selected values become one text row.

    Values are text-marked (none/single/double), wrapped with prefix/suffix,
    and always joined with a comma.
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        if column not in df.columns:
            raise KeyError(f"字段不存在：{column}")
    if config.text_marking not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效。")

    rows: list[dict[str, Any]] = []
    for position, values in enumerate(df[columns].itertuples(index=False, name=None), 1):
        items = [
            _wrap(_mark(_text_of(value), config.text_marking), config.prefix, config.suffix)
            for value in values
        ]
        rows.append({
            ROW_NUMBER_COLUMN: position,
            ROW_RESULT_COLUMN: _join(items, COLUMN_TO_ROW_DELIMITER, config.connector),
        })
    return pd.DataFrame(rows, columns=[ROW_NUMBER_COLUMN, ROW_RESULT_COLUMN])
