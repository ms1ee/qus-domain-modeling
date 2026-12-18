"""行列转换模块：行转列（聚合合并）与列转行（逐行拼接，支持文本标记）。"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

TRANSFORM_MODES = ("row_to_column", "column_to_row")
TEXT_MARKS = {"none": "", "single": "'", "double": '"'}


@dataclass
class Transformation:
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking_mode: str = "none"

    def validate(self) -> None:
        if self.mode not in TRANSFORM_MODES:
            raise ValueError("不支持的转换模式。")
        if not self.delimiter:
            raise ValueError("分隔符不能为空。")
        if self.text_marking_mode not in TEXT_MARKS:
            raise ValueError("不支持的文本标记方式。")


def _to_text(value) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _mark(text: str, marking: str) -> str:
    quote = TEXT_MARKS[marking]
    return f"{quote}{text}{quote}" if quote else text


def _check_columns(df: pd.DataFrame, columns) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为 pandas.DataFrame 类型。")
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  transformation: Transformation) -> pd.DataFrame:
    """行转列：按关键字段聚合，将同一关键字段下的值合并到一个单元格。

    每个值输出为 prefix + 值 + suffix，值之间使用 delimiter 连接；
    connector 用于连接关键字段与合并结果（输出列“键值连接结果”）。
    """
    t = transformation
    t.validate()
    _check_columns(df, [key_column, value_column])
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    merged_col = f"{value_column}合并"
    rows = []
    for key, group in df.groupby(key_column, sort=False, dropna=False):
        merged = t.delimiter.join(
            f"{t.prefix}{_to_text(v)}{t.suffix}" for v in group[value_column]
        )
        key_text = _to_text(key)
        rows.append({
            key_column: key_text,
            merged_col: merged,
            "键值连接结果": f"{key_text}{t.connector}{merged}",
        })
    return pd.DataFrame(rows, columns=[key_column, merged_col, "键值连接结果"])


def column_to_row(df: pd.DataFrame, value_columns, transformation: Transformation) -> pd.DataFrame:
    """列转行（逐行模式）：将每行所选字段拼接为一个文本。

    每个单元格输出为 prefix + [字段名+connector] + 标记后的值 + suffix，
    各单元格之间使用 delimiter 连接。
    """
    t = transformation
    t.validate()
    value_columns = list(value_columns)
    if not value_columns:
        raise ValueError("请至少选择一个字段。")
    _check_columns(df, value_columns)
    lines = []
    for _, row in df[value_columns].iterrows():
        items = []
        for col in value_columns:
            label = f"{col}{t.connector}" if t.connector else ""
            items.append(f"{t.prefix}{label}{_mark(_to_text(row[col]), t.text_marking_mode)}{t.suffix}")
        lines.append(t.delimiter.join(items))
    return pd.DataFrame({"行号": list(range(1, len(lines) + 1)), "行文本": lines})


def apply_transformation(df: pd.DataFrame, transformation: Transformation,
                         key_column=None, value_columns=None, value_column=None) -> pd.DataFrame:
    """根据转换模式分派到对应的转换函数。"""
    if transformation.mode == "row_to_column":
        if key_column is None or value_column is None:
            raise ValueError("行转列需要指定关键字段和值字段。")
        return row_to_column(df, key_column, value_column, transformation)
    return column_to_row(df, value_columns or [], transformation)
