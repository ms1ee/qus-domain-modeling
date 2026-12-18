"""Splitting datasets by field values and exporting to Excel / CSV."""
from __future__ import annotations

import codecs
import os
import re
from typing import Callable

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
CSV_DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t"}
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
Formatter = Callable[[pd.DataFrame], pd.DataFrame]


def is_legal_sheet_name(name: str) -> bool:
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _ILLEGAL_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_legal_sheet_name(value, used: set[str] | None = None) -> str:
    """Convert a field value into a legal Excel sheet name (unique within 'used' if given)."""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if used is None:
        return text
    candidate = text
    index = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def plan_sheet_names(keys: list[str]) -> dict[str, str]:
    used: set[str] = set()
    return {key: make_legal_sheet_name(key, used) for key in keys}


def make_safe_filename(value) -> str:
    text = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip()
    return text[:100] or "未命名"


def _unique_path(directory: str, base: str, ext: str, used: set[str]) -> str:
    candidate = base
    index = 1
    while candidate.lower() in {u.lower() for u in used}:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate)
    return os.path.join(directory, candidate + ext)


def split_by_field(df: pd.DataFrame, field_name) -> dict[str, pd.DataFrame]:
    """Split the frame by the distinct values of a field. Missing values form a '缺失值' group."""
    if field_name not in df.columns:
        raise ValueError(f"字段 '{field_name}' 不存在。")
    if df.empty:
        raise ValueError("数据为空，无法拆分。")
    group_key = df[field_name].where(df[field_name].notna(), "缺失值").astype(str)
    groups: dict[str, pd.DataFrame] = {}
    for key, sub in df.groupby(group_key, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def _check_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_split_excel(groups: dict[str, pd.DataFrame], output_dir: str,
                       formatter: Formatter | None = None) -> list[str]:
    """One independent Excel file per group; the sheet is named by the legal field value."""
    os.makedirs(output_dir, exist_ok=True)
    sheet_names = plan_sheet_names(list(groups.keys()))
    used_files: set[str] = set()
    paths: list[str] = []
    for key, sub in groups.items():
        data = formatter(sub) if formatter else sub
        path = _unique_path(output_dir, make_safe_filename(key), ".xlsx", used_files)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_names[key], index=False)
        paths.append(os.path.abspath(path))
    return paths


def export_split_csv(groups: dict[str, pd.DataFrame], output_dir: str, delimiter: str,
                     encoding: str, formatter: Formatter | None = None) -> list[str]:
    _check_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used_files: set[str] = set()
    paths: list[str] = []
    for key, sub in groups.items():
        data = formatter(sub) if formatter else sub
        path = _unique_path(output_dir, make_safe_filename(key), ".csv", used_files)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths


def export_dataframe(df: pd.DataFrame, path: str, csv_delimiter: str = ",",
                     csv_encoding: str = "utf-8-sig", formatter: Formatter | None = None) -> str:
    """Export a single frame to .xlsx or .csv depending on the file extension."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".xlsx", ".csv"):
        raise ValueError("导出文件仅支持 .xlsx 或 .csv 格式。")
    _check_encoding(csv_encoding)
    data = formatter(df) if formatter else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".xlsx":
        data.to_excel(path, index=False, engine="openpyxl")
    else:
        data.to_csv(path, sep=csv_delimiter, index=False, encoding=csv_encoding)
    return os.path.abspath(path)
