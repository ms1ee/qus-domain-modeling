"""Split datasets by field values and export them to Excel or CSV files."""
from __future__ import annotations

import codecs
import os
import re

import pandas as pd

INVALID_NAME_PATTERN = re.compile(r"[\[\]:*?/\\\x00-\x1f]")
MAX_SHEET_NAME_LENGTH = 31


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def validate_delimiter(delimiter: str) -> str:
    if delimiter is None or len(delimiter) != 1:
        raise ValueError("分隔符必须为单个字符。")
    return delimiter


def _key_text(value) -> str:
    if pd.isna(value):
        return "空值"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_field(df: pd.DataFrame, column: str) -> dict:
    """Split a dataset by the values of one field: {value text: DataFrame}."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    keys = df[column].map(_key_text)
    return {str(key): group.copy() for key, group in df.groupby(keys, sort=False)}


def sanitize_name(text, max_length: int = MAX_SHEET_NAME_LENGTH) -> str:
    """Make a legal Excel worksheet / file name from arbitrary text."""
    cleaned = INVALID_NAME_PATTERN.sub("_", str(text)).strip().strip("'")
    if not cleaned:
        cleaned = "未命名"
    return cleaned[:max_length]


def make_unique_names(keys, max_length: int = MAX_SHEET_NAME_LENGTH) -> dict:
    """Map each key to a unique, legal name (case-insensitive uniqueness)."""
    used = set()
    mapping = {}
    for key in keys:
        base = sanitize_name(key, max_length)
        name = base
        counter = 2
        while name.lower() in used:
            suffix = f"_{counter}"
            name = base[:max_length - len(suffix)] + suffix
            counter += 1
        used.add(name.lower())
        mapping[key] = name
    return mapping


def export_split_excel(splits: dict, output_dir: str, formatter=None) -> list:
    """Write each split to its own .xlsx file; the sheet name equals the legal field value."""
    os.makedirs(output_dir, exist_ok=True)
    names = make_unique_names(list(splits.keys()))
    paths = []
    for key, frame in splits.items():
        name = names[key]
        data = formatter(frame) if formatter else frame
        path = os.path.join(output_dir, f"{name}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=name, index=False)
        paths.append(path)
    return paths


def export_excel_file(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1", formatter=None) -> str:
    data = formatter(df) if formatter else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sanitize_name(sheet_name), index=False)
    return path


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
               encoding: str = "utf-8-sig", formatter=None) -> str:
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    data = formatter(df) if formatter else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_split_csv(splits: dict, output_dir: str, delimiter: str = ",",
                     encoding: str = "utf-8-sig", formatter=None) -> list:
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    names = make_unique_names(list(splits.keys()))
    paths = []
    for key, frame in splits.items():
        data = formatter(frame) if formatter else frame
        path = os.path.join(output_dir, f"{names[key]}.csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
