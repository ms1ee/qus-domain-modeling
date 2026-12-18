"""Data splitting by field values and export to Excel / CSV."""

from __future__ import annotations

import codecs
import os
import re
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd

EXPORT_FORMATS = ("excel", "csv")
MAX_SHEET_NAME_LENGTH = 31
MAX_SPLIT_VALUES = 100
_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_ILLEGAL_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

Formatter = Callable[[pd.DataFrame], pd.DataFrame]


@dataclass
class ExportConfig:
    format: str = "csv"
    delimiter: str = ","
    encoding: str = "utf-8-sig"
    applies_formatting: bool = False


@dataclass
class ExportFile:
    file_path: str
    worksheet_name: str
    format: str


def check_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def sanitize_sheet_name(value: Any) -> str:
    """Make a legal Excel worksheet name (max 31 chars, no []:*?/\\)."""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "空值"
    return text[:MAX_SHEET_NAME_LENGTH]


def sanitize_file_name(value: Any) -> str:
    text = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return text or "空值"


def _label_of(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_field(df: pd.DataFrame, field: Any) -> dict[str, pd.DataFrame]:
    """Split a DataFrame by the distinct values of a field (missing values excluded)."""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    parts: dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(field, sort=False, dropna=True):
        label = _label_of(value)
        unique_label = label
        counter = 2
        while unique_label in parts:
            unique_label = f"{label}_{counter}"
            counter += 1
        parts[unique_label] = group.reset_index(drop=True)
    if not parts:
        raise ValueError("该字段没有可用于拆分的非空取值。")
    return parts


def _unique_name(name: str, used: set[str]) -> str:
    candidate = name
    counter = 2
    while candidate.lower() in used:
        candidate = f"{name}_{counter}"
        counter += 1
    used.add(candidate.lower())
    return candidate


def export_split_excel(parts: dict[str, pd.DataFrame], output_dir: str,
                       formatter: Formatter | None = None) -> list[ExportFile]:
    """One Excel file per split value; the worksheet is named by the (sanitized) value."""
    os.makedirs(output_dir, exist_ok=True)
    results: list[ExportFile] = []
    used_files: set[str] = set()
    for value, part in parts.items():
        data = formatter(part) if formatter else part
        sheet_name = sanitize_sheet_name(value)
        base = _unique_name(sanitize_file_name(value), used_files)
        path = os.path.join(output_dir, f"{base}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        results.append(ExportFile(file_path=os.path.abspath(path), worksheet_name=sheet_name, format="excel"))
    return results


def export_split_csv(parts: dict[str, pd.DataFrame], output_dir: str, config: ExportConfig,
                     formatter: Formatter | None = None) -> list[ExportFile]:
    """Batch export each split part to CSV with the given delimiter and encoding."""
    if config.delimiter == "":
        raise ValueError("分隔符不能为空。")
    check_encoding(config.encoding)
    os.makedirs(output_dir, exist_ok=True)
    results: list[ExportFile] = []
    used_files: set[str] = set()
    for value, part in parts.items():
        data = formatter(part) if formatter else part
        base = _unique_name(sanitize_file_name(value), used_files)
        path = os.path.join(output_dir, f"{base}.csv")
        data.to_csv(path, sep=config.delimiter, index=False, encoding=config.encoding)
        results.append(ExportFile(file_path=os.path.abspath(path), worksheet_name="", format="csv"))
    return results
