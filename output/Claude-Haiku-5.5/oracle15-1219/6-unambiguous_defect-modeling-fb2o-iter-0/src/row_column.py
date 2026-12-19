"""Row-to-column and column-to-row transformations."""

import csv
from typing import List, Optional, Sequence

import pandas as pd

from src.config import DELIMITER_CANDIDATES, QUOTING_MODES


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def detect_delimiter(series: pd.Series) -> str:
    """Automatically detect the most frequent delimiter among comma, semicolon, space and tab."""
    texts = series.dropna().astype(str)
    best, best_count = None, 0
    for candidate in DELIMITER_CANDIDATES:
        total = sum(text.count(candidate) for text in texts)
        if total > best_count:
            best, best_count = candidate, total
    if best is None:
        raise ValueError("未能自动识别分隔符（支持逗号、分号、空格、制表符）。")
    return best


def split_tokens(text: str, delimiter: str) -> List[str]:
    """Split a text value into tokens, honouring double quotes for non-space delimiters."""
    if delimiter == " ":
        parts = text.split()
    else:
        try:
            parts = next(csv.reader([text], delimiter=delimiter, quotechar='"',
                                    skipinitialspace=True), [])
        except csv.Error:
            parts = text.split(delimiter)
    tokens = []
    for part in parts:
        token = part.strip()
        if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
            token = token[1:-1]
        if token:
            tokens.append(token)
    return tokens


def apply_quoting(token: str, mode: str, delimiter: str) -> str:
    """Apply a text marking mode to a token."""
    if mode not in QUOTING_MODES:
        raise ValueError("不支持的文本标记方式。")
    if mode == "none":
        return token
    if mode == "double":
        return '"' + token.replace('"', '""') + '"'
    if mode == "single":
        return "'" + token.replace("'", "''") + "'"
    special = ['"', "'", "\n", "\r", delimiter]
    if any(ch and ch in token for ch in special):
        return '"' + token.replace('"', '""') + '"'
    return token


def row_to_column(df: pd.DataFrame, key_field: str, value_fields: Sequence[str],
                  connector: str = "_", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Convert rows to columns.

    Rows sharing the same key value are aggregated into one output row. Each value
    field produces one column per occurrence, named
    f"{prefix}{value_field}{connector}{sequence}{suffix}".
    """
    _ensure_column(df, key_field)
    if isinstance(value_fields, str):
        value_fields = [value_fields]
    value_fields = list(value_fields)
    if not value_fields:
        raise ValueError("请至少选择一个值字段。")
    for vf in value_fields:
        _ensure_column(df, vf)
        if vf == key_field:
            raise ValueError("值字段不能与聚合关键字段相同。")

    base = df.dropna(subset=[key_field])
    result = base[[key_field]].drop_duplicates().reset_index(drop=True)
    for vf in value_fields:
        sub = base[[key_field, vf]].copy()
        sub["_seq"] = sub.groupby(key_field).cumcount() + 1
        wide = sub.pivot(index=key_field, columns="_seq", values=vf)
        wide.columns = [f"{prefix}{vf}{connector}{seq}{suffix}" for seq in wide.columns]
        wide = wide.reset_index()
        result = result.merge(wide, on=key_field, how="left")
    return result


def column_to_row(df: pd.DataFrame, field: str, delimiter: Optional[str] = None,
                  connector: str = "_", prefix: str = "", suffix: str = "",
                  quoting_mode: str = "none") -> pd.DataFrame:
    """Split a delimited column into one row per token (row-by-row mode).

    Each output row keeps the other columns of the source row. The key column
    f"{field}_key" is f"{source_row_number}{connector}{token_sequence}". Each token
    is written as prefix + quoted token + suffix.
    """
    _ensure_column(df, field)
    if quoting_mode not in QUOTING_MODES:
        raise ValueError("不支持的文本标记方式。")
    if delimiter is None:
        delimiter = detect_delimiter(df[field])

    key_col = f"{field}_key"
    other = [c for c in df.columns if c != field]
    columns = [key_col] + other + [field]
    records = []
    for row_no, (_, row) in enumerate(df.iterrows(), start=1):
        value = row[field]
        if pd.isna(value):
            continue
        tokens = split_tokens(str(value), delimiter)
        for seq, token in enumerate(tokens, start=1):
            rec = {key_col: f"{row_no}{connector}{seq}"}
            for col in other:
                rec[col] = row[col]
            rec[field] = prefix + apply_quoting(token, quoting_mode, delimiter) + suffix
            records.append(rec)
    if not records:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(records, columns=columns)
