"""Row-column transformation: row-to-column aggregation and row-by-row column-to-row conversion."""

from typing import List, Sequence

import pandas as pd

TEXT_MARKS = ("none", "single", "double")
_MARK_CHARS = {"single": "'", "double": '"'}


def _mark_text(value, mode: str) -> str:
    text = str(value)
    if mode == "none":
        return text
    quote = _MARK_CHARS[mode]
    return f"{quote}{text.replace(quote, quote * 2)}{quote}"


def _decorate(text: str, prefix: str, suffix: str) -> str:
    return f"{prefix}{text}{suffix}"


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """
    Group rows by the key column and merge the value column of each group into one cell.
    Items are decorated with prefix/suffix and joined by delimiter + connector.
    """
    for column in (key_column, value_column):
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")
    if key_column == value_column:
        raise ValueError("关键字段与值字段不能相同。")
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    separator = delimiter + connector
    subset = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    rows = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [_decorate(str(v), prefix, suffix) for v in group[value_column]]
        rows.append({key_column: key, value_column: separator.join(items)})
    return pd.DataFrame(rows, columns=[key_column, value_column])


def column_to_row(df: pd.DataFrame, columns: Sequence[str], text_mark: str = "none",
                  prefix: str = "", suffix: str = "", connector: str = "",
                  result_column: str = "combined") -> pd.DataFrame:
    """
    Row-by-row mode: each record's selected column values are combined into one text cell.
    The delimiter is always a comma; connector is appended after each comma.
    """
    if not columns:
        raise ValueError("请至少选择一个字段。")
    for column in columns:
        if column not in df.columns:
            raise ValueError(f"字段不存在：{column}")
    if text_mark not in TEXT_MARKS:
        raise ValueError("不支持的文本标记方式。")
    separator = "," + connector
    lines: List[str] = []
    for _, row in df[list(columns)].iterrows():
        items = []
        for column in columns:
            value = row[column]
            text = "" if pd.isna(value) else _mark_text(value, text_mark)
            items.append(_decorate(text, prefix, suffix))
        lines.append(separator.join(items))
    return pd.DataFrame({result_column: lines})
