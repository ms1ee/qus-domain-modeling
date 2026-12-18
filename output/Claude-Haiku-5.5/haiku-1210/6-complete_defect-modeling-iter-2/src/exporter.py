"""Dataset splitting by field values and Excel export."""

import os
import re
from dataclasses import dataclass
from typing import Dict, Optional, Set

import pandas as pd

from src.data_processor import FormattingRule, apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class OutputFile:
    filePath: str
    worksheetName: str


def _unique_name(name: str, used: Set[str], max_length: int) -> str:
    """Return a name truncated to max_length and made unique (case-insensitive)."""
    base = name[:max_length]
    candidate = base
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[:max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def sanitize_sheet_name(value: object, used: Optional[Set[str]] = None) -> str:
    """Convert a field value into a legal Excel worksheet name."""
    if used is None:
        used = set()
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    return _unique_name(text, used, MAX_SHEET_NAME_LENGTH)


def sanitize_file_name(value: object) -> str:
    """Convert a field value into a legal file name (without extension)."""
    text = INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return text[:100] if text else "output"


def split_by_field(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the distinct non-missing values of a field."""
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(field_name, sort=False):
        groups[str(value)] = group.reset_index(drop=True)
    return groups


def export_dataframe(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """Write a DataFrame to an Excel file with one worksheet."""
    absolute = os.path.abspath(path)
    os.makedirs(os.path.dirname(absolute), exist_ok=True)
    safe_sheet = sanitize_sheet_name(sheet_name)
    with pd.ExcelWriter(absolute, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=safe_sheet, index=False)
    return absolute


def export_split_files(df: pd.DataFrame, field_name: str, output_dir: str,
                       rule: Optional[FormattingRule] = None) -> list:
    """Split by field value and export each group to an independent Excel file.

    The legal field value is used as the worksheet name (and file name).
    If rule is given, the formatting rule is applied to each group before export.
    """
    groups = split_by_field(df, field_name)
    if not groups:
        raise ValueError("拆分字段没有有效的取值")
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    outputs = []
    for value, group in groups.items():
        sheet_name = sanitize_sheet_name(value)
        file_name = _unique_name(sanitize_file_name(value), used_files, 100) + ".xlsx"
        data = apply_formatting_rule(group, rule) if rule is not None else group
        path = export_dataframe(data, os.path.join(output_dir, file_name), sheet_name)
        outputs.append(OutputFile(filePath=path, worksheetName=sheet_name))
    return outputs
