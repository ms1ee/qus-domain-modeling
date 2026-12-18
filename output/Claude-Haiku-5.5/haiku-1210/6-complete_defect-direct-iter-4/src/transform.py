"""Row-column transformation module (row-to-column aggregation and column-to-row listing)."""
from __future__ import annotations

from typing import Dict

import pandas as pd

from analysis import ensure_column

DELIMITER_OPTIONS: Dict[str, tuple] = {
    "1": ("逗号 ,", ","),
    "2": ("分号 ;", ";"),
    "3": ("竖线 |", "|"),
    "4": ("空格", " "),
    "5": ("换行", "\n"),
    "6": ("制表符", "\t"),
    "7": ("无分隔符", ""),
}

QUOTE_MODES = {
    "none": "不加标记",
    "single": "单引号 '",
    "double": "双引号 \"",
}


def _to_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def row_to_column(df: pd.DataFrame, key_column: str, value_column: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Aggregate values by key.

    For each key, the values of value_column are decorated with prefix/suffix and joined
    by delimiter into column '合并结果'. If a connector is given, an extra column '组合文本'
    contains key + connector + merged values.
    """
    ensure_column(df, key_column)
    ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同")

    subset = df[[key_column, value_column]].dropna(subset=[key_column, value_column])
    records = []
    for key, group in subset.groupby(key_column, sort=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_column]]
        merged = delimiter.join(items)
        record = {key_column: key, "合并结果": merged}
        if connector:
            record["组合文本"] = f"{_to_text(key)}{connector}{merged}"
        records.append(record)

    columns = [key_column, "合并结果"] + (["组合文本"] if connector else [])
    return pd.DataFrame(records, columns=columns)


def quote_text(text: str, quote: str) -> str:
    """Wrap text with single or double quotes (quotes inside are escaped by doubling)."""
    if quote == "single":
        return "'" + text.replace("'", "''") + "'"
    if quote == "double":
        return '"' + text.replace('"', '""') + '"'
    return text


def column_to_row(df: pd.DataFrame, column: str, quote: str = "none",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-by-row mode: convert each non-empty value of a column into a text item.

    Returns a DataFrame with columns '行号' and '转换结果'.
    """
    ensure_column(df, column)
    if quote not in QUOTE_MODES:
        raise ValueError("文本标记方式必须为 none、single 或 double")
    rows = []
    for position, value in enumerate(df[column].tolist(), start=1):
        if pd.isna(value):
            continue
        text = f"{prefix}{_to_text(value)}{suffix}"
        rows.append({"行号": position, "转换结果": quote_text(text, quote)})
    return pd.DataFrame(rows, columns=["行号", "转换结果"])


def join_converted(result: pd.DataFrame, delimiter: str = ",") -> str:
    """Join the items produced by column_to_row into one string."""
    return delimiter.join(str(v) for v in result["转换结果"].tolist())
