"""Row-column transformation: row-to-column pivot and column-to-row explode."""
from __future__ import annotations

import re
from typing import List, Optional

import numpy as np
import pandas as pd

CANDIDATE_DELIMITERS = ["\t", ";", ",", " "]  # priority order for ties
TEXT_MARKS = {"single": "'", "double": '"', "none": ""}


def detect_delimiter(series: pd.Series) -> Optional[str]:
    """Automatically recognize comma, semicolon, space or Tab delimiter."""
    sample = series.dropna().astype(str).head(200)
    if sample.empty:
        return None
    best: Optional[str] = None
    best_score = 0
    for delim in CANDIDATE_DELIMITERS:
        score = int(sample.str.contains(re.escape(delim), regex=True).sum())
        if score > best_score:
            best, best_score = delim, score
    return best


def split_cell(value, delimiter: str) -> List[str]:
    if value is None or pd.isna(value):
        return []
    text = str(value)
    parts = text.split() if delimiter == " " else text.split(delimiter)
    return [p.strip() for p in parts if p.strip() != ""]


def _wrap(item: str, prefix: str, suffix: str, mark: str) -> str:
    return f"{mark}{prefix}{item}{suffix}{mark}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  connector: str = "_", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate rows by key; values of each key are spread into columns
    named '<value_column><connector><sequence>'."""
    for col in (key_column, value_column):
        if col not in df.columns:
            raise ValueError(f"字段不存在: {col}")
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    work = df[[key_column, value_column]].dropna(subset=[key_column, value_column]).copy()
    if work.empty:
        raise ValueError("没有可用于转换的数据。")
    work["_seq"] = work.groupby(key_column).cumcount() + 1
    work["_val"] = work[value_column].map(lambda v: f"{prefix}{v}{suffix}")
    wide = work.pivot(index=key_column, columns="_seq", values="_val")
    wide.columns = [f"{value_column}{connector}{int(c)}" for c in wide.columns]
    return wide.reset_index()


def column_to_row(df: pd.DataFrame, column: str, delimiter: Optional[str] = None,
                  prefix: str = "", suffix: str = "", text_mark: str = "none",
                  connector: Optional[str] = None) -> pd.DataFrame:
    """Split delimited values of `column` into separate rows (row-by-row mode).

    delimiter: None for automatic detection.
    text_mark: 'single' | 'double' | 'none'.
    connector: if given, adds a '<column>_合并' column joining the formatted
               items of each original row with the connector.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    if text_mark not in TEXT_MARKS:
        raise ValueError("文本标记方式无效。")
    mark = TEXT_MARKS[text_mark]
    if delimiter is None:
        delimiter = detect_delimiter(df[column])
        if delimiter is None:
            raise ValueError("未能自动识别分隔符，请手动指定分隔符。")
    result = df.reset_index(drop=True).copy()
    items = result[column].map(lambda v: split_cell(v, delimiter))
    if connector is not None:
        result[f"{column}_合并"] = items.map(
            lambda lst: connector.join(_wrap(x, prefix, suffix, mark) for x in lst)
        )
    result[column] = items.map(
        lambda lst: [_wrap(x, prefix, suffix, mark) for x in lst] if lst else [None]
    )
    return result.explode(column).reset_index(drop=True)
