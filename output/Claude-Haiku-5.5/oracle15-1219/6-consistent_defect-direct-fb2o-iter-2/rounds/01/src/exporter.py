"""Data splitting and export: Excel (multi-sheet / independent files), CSV."""

from __future__ import annotations

import codecs
import os
import re

import pandas as pd

from data_processor import apply_format_rules

SHEET_NAME_MAX = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def is_legal_sheet_name(name) -> bool:
    """Check whether a value can be used directly as an Excel worksheet name."""
    text = str(name)
    if not text.strip():
        return False
    if len(text) > SHEET_NAME_MAX:
        return False
    if _INVALID_SHEET_CHARS.search(text):
        return False
    if text.startswith("'") or text.endswith("'"):
        return False
    return True


def sanitize_sheet_name(name) -> str:
    """Make a legal worksheet name from an arbitrary value."""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    return text[:SHEET_NAME_MAX] or "Sheet"


def build_sheet_names(keys) -> dict:
    """Map each group key to a unique, legal worksheet name."""
    mapping = {}
    used = set()
    for key in keys:
        base = str(key) if is_legal_sheet_name(key) else sanitize_sheet_name(key)
        name = base
        index = 2
        while name.lower() in used:
            suffix = f"_{index}"
            name = base[:SHEET_NAME_MAX - len(suffix)] + suffix
            index += 1
        used.add(name.lower())
        mapping[key] = name
    return mapping


def split_by_column(df: pd.DataFrame, column) -> dict:
    """Split the dataset into groups by the values of a categorical field."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    for value, sub in df.groupby(column, sort=False, dropna=False):
        key = "空值" if pd.isna(value) else str(value)
        groups[key] = sub.copy()
    if not groups:
        raise ValueError("拆分结果为空")
    return groups


def _ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def _safe_filename(text: str) -> str:
    name = _INVALID_FILE_CHARS.sub("_", str(text)).strip("_")
    return name or "data"


def export_split_excel(groups: dict, path: str, rules: dict | None = None) -> dict:
    """Write each group as a worksheet of one Excel file. Returns {key: sheet_name}."""
    if not groups:
        raise ValueError("没有可导出的数据")
    _ensure_parent_dir(path)
    names = build_sheet_names(groups.keys())
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            apply_format_rules(sub, rules).to_excel(writer, sheet_name=names[key], index=False)
    return names


def export_split_files(groups: dict, out_dir: str, rules: dict | None = None) -> list:
    """Write each group as an independent Excel file. Returns the list of file paths."""
    if not groups:
        raise ValueError("没有可导出的数据")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for key, sub in groups.items():
        base = _safe_filename(key)
        file_name = f"{base}.xlsx"
        index = 2
        while file_name.lower() in used:
            file_name = f"{base}_{index}.xlsx"
            index += 1
        used.add(file_name.lower())
        path = os.path.join(out_dir, file_name)
        apply_format_rules(sub, rules).to_excel(path, index=False)
        paths.append(path)
    return paths


def export_excel_single(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1",
                        rules: dict | None = None) -> str:
    """Export one DataFrame to a single Excel worksheet."""
    _ensure_parent_dir(path)
    name = str(sheet_name) if is_legal_sheet_name(sheet_name) else sanitize_sheet_name(sheet_name)
    apply_format_rules(df, rules).to_excel(path, sheet_name=name, index=False, engine="openpyxl")
    return path


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig",
               rules: dict | None = None) -> str:
    """Export one DataFrame to a CSV file with the given delimiter and encoding."""
    if len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符")
    _validate_encoding(encoding)
    _ensure_parent_dir(path)
    apply_format_rules(df, rules).to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path


def export_csv_groups(groups: dict, out_dir: str, delimiter: str = ",",
                      encoding: str = "utf-8-sig", rules: dict | None = None) -> list:
    """Batch export each group to its own CSV file. Returns the list of file paths."""
    if not groups:
        raise ValueError("没有可导出的数据")
    if len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符")
    _validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for key, sub in groups.items():
        base = _safe_filename(key)
        file_name = f"{base}.csv"
        index = 2
        while file_name.lower() in used:
            file_name = f"{base}_{index}.csv"
            index += 1
        used.add(file_name.lower())
        path = os.path.join(out_dir, file_name)
        apply_format_rules(sub, rules).to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths
