"""数据格式操作：行列转换（行转列聚合、列转行拆分）。"""
from __future__ import annotations

from typing import List, Optional

import pandas as pd

DELIMITERS = {",": "逗号(,)", ";": "分号(;)", " ": "空格( )", "\t": "Tab制表符"}
TEXT_MARKING_MODES = {"none": "无标记", "single": "单引号", "double": "双引号"}
_QUOTES = {"single": "'", "double": '"'}


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """自动识别常见分隔符（逗号/分号/空格/Tab），返回出现次数最多者；无法识别返回 None。"""
    counts = {delimiter: 0 for delimiter in DELIMITERS}
    for value in series.dropna().astype(str).head(500):
        for delimiter in DELIMITERS:
            counts[delimiter] += value.count(delimiter)
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else None


def row_to_column(df: pd.DataFrame, key_field: str, value_field: str,
                  connector: str = ",", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """行转列（聚合）：按键字段分组，将值字段的多行合并为一行的一列。"""
    _check_column(df, key_field)
    _check_column(df, value_field)
    if key_field == value_field:
        raise ValueError("聚合键字段与值字段不能相同。")
    subset = df[[key_field, value_field]].dropna(subset=[key_field, value_field])
    result_col = f"{value_field}_合并"
    rows = []
    for key, group in subset.groupby(key_field, sort=False):
        texts = [f"{prefix}{value}{suffix}" for value in group[value_field]]
        rows.append({key_field: key, result_col: connector.join(texts)})
    return pd.DataFrame(rows, columns=[key_field, result_col])


def _split_value(text: str, delimiter: str) -> List[str]:
    if delimiter == " ":
        parts = text.split()
    else:
        parts = text.split(delimiter)
    return [part.strip() for part in parts if part.strip()]


def _mark(item: str, text_marking_mode: str) -> str:
    quote = _QUOTES.get(text_marking_mode)
    return f"{quote}{item}{quote}" if quote else item


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str],
                  text_marking_mode: str = "none", prefix: str = "",
                  suffix: str = "") -> pd.DataFrame:
    """列转行（逐行模式）：按分隔符拆分单元格，每个元素展开为一行。"""
    _check_column(df, column)
    if text_marking_mode not in TEXT_MARKING_MODES:
        raise ValueError("文本标记方式无效，应为 none、single 或 double。")
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("无法自动识别分隔符，请手动指定分隔符。")
    if delimiter not in DELIMITERS:
        raise ValueError("分隔符无效。")

    base = df.reset_index(drop=True)
    records = []
    for _, row in base.iterrows():
        value = row[column]
        items = [] if pd.isna(value) else _split_value(str(value), delimiter)
        if not items:
            record = row.to_dict()
            record[column] = None
            records.append(record)
            continue
        for item in items:
            record = row.to_dict()
            record[column] = f"{prefix}{_mark(item, text_marking_mode)}{suffix}"
            records.append(record)
    return pd.DataFrame(records, columns=base.columns)
