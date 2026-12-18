"""Data splitting and export utilities."""
from __future__ import annotations

import codecs
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence

import pandas as pd

from data_processor import apply_formatting_rules

MAX_SHEET_NAME_LENGTH = 31
DEFAULT_SHEET_NAME = "Sheet"
DEFAULT_FILE_NAME = "未命名"
NULL_GROUP_NAME = "空值"
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _group_label(value: Any) -> str:
    return NULL_GROUP_NAME if pd.isna(value) else str(value)


def sanitize_sheet_name(name: Any, used_names: Iterable[str] = ()) -> str:
    """Convert a value into a legal, unique Excel worksheet name."""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH].strip()
    if not cleaned:
        cleaned = DEFAULT_SHEET_NAME
    taken = {str(n).lower() for n in used_names}
    candidate = cleaned
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = cleaned[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name: Any) -> str:
    """Convert a value into a legal file name (without extension)."""
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip().rstrip(".")
    return cleaned or DEFAULT_FILE_NAME


def split_by_field(df: pd.DataFrame, field: Any) -> Dict[str, pd.DataFrame]:
    """Split a dataset by the values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups: Dict[str, pd.DataFrame] = {}
    for key, group in df.groupby(field, dropna=False, sort=False):
        groups[_group_label(key)] = group.reset_index(drop=True)
    return groups


def build_sheet_names(labels: Iterable[str]) -> Dict[str, str]:
    """Map each group label to a legal and unique worksheet name."""
    used: List[str] = []
    mapping: Dict[str, str] = {}
    for label in labels:
        name = sanitize_sheet_name(label, used)
        used.append(name)
        mapping[label] = name
    return mapping


def _ensure_dir(path: str) -> str:
    directory = os.path.abspath(os.path.expanduser(path))
    os.makedirs(directory, exist_ok=True)
    return directory


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str,
                       rules: Optional[Sequence[Dict[str, Any]]] = None) -> List[str]:
    """Write each group as an independent Excel file; the worksheet is named after the legal field value."""
    directory = _ensure_dir(output_dir)
    sheet_map = build_sheet_names(groups.keys())
    used_files: set = set()
    paths: List[str] = []
    for label, data in groups.items():
        base = sanitize_file_name(label)
        file_name = base
        index = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{index}"
            index += 1
        used_files.add(file_name.lower())
        path = os.path.join(directory, f"{file_name}.xlsx")
        prepared = apply_formatting_rules(data, rules)
        prepared.to_excel(path, sheet_name=sheet_map[label], index=False)
        paths.append(path)
    return paths


def export_csv_batch(groups: Dict[str, pd.DataFrame], output_dir: str, delimiter: str = ",",
                     encoding: str = "utf-8-sig",
                     rules: Optional[Sequence[Dict[str, Any]]] = None) -> List[str]:
    """Batch export groups to CSV files with the given delimiter and encoding."""
    if not delimiter:
        raise ValueError("CSV分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    directory = _ensure_dir(output_dir)
    used_files: set = set()
    paths: List[str] = []
    for label, data in groups.items():
        base = sanitize_file_name(label)
        file_name = base
        index = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{index}"
            index += 1
        used_files.add(file_name.lower())
        path = os.path.join(directory, f"{file_name}.csv")
        prepared = apply_formatting_rules(data, rules)
        prepared.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1",
                 rules: Optional[Sequence[Dict[str, Any]]] = None) -> str:
    """Export a single DataFrame to an Excel file."""
    target = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if not target.lower().endswith(".xlsx"):
        target += ".xlsx"
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    prepared = apply_formatting_rules(df, rules)
    prepared.to_excel(target, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return target
