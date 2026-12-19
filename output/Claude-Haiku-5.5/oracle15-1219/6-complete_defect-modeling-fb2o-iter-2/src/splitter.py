"""Rule-based dataset splitting and export: one Excel file per categorical value,
with a legal worksheet name derived from the value."""
from __future__ import annotations

import os
import re

import pandas as pd

from src import data_processor as dp
from src.data_processor import FormattingRule

MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "未知"
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\[\]]')


def is_legal_sheet_name(name: str) -> bool:
    """Check Excel worksheet name legality (1-31 chars, no []:*?/\\, not starting/ending with ')."""
    if not isinstance(name, str) or not 1 <= len(name) <= MAX_SHEET_NAME_LENGTH:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_sheet_name(value) -> str:
    """Convert a field value into a legal worksheet name."""
    label = EMPTY_LABEL if pd.isna(value) else str(value)
    name = _INVALID_SHEET_CHARS.sub("_", label).strip().strip("'")
    if not name:
        name = "Sheet"
    return name[:MAX_SHEET_NAME_LENGTH]


def make_file_name(sheet_name: str, used: set) -> str:
    """Create a unique, legal Excel file name from the sheet name."""
    base = _INVALID_FILE_CHARS.sub("_", sheet_name) or "export"
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate + ".xlsx"


def split_and_export(df: pd.DataFrame, field_name: str, output_dir: str,
                     rule: FormattingRule | None = None) -> list[dict]:
    """Split df by the values of field_name and export each group to its own Excel file.

    Returns a list of dicts: fileName, sheetName, filePath, rowCount.
    """
    if field_name not in df.columns:
        raise ValueError(f"字段不存在: {field_name}")
    if df.empty:
        raise ValueError("数据为空，无法拆分导出")
    os.makedirs(output_dir, exist_ok=True)
    used_files: set = set()
    exported = []
    for value, group in df.groupby(field_name, sort=False, dropna=False):
        sheet_name = make_sheet_name(value)
        if not is_legal_sheet_name(sheet_name):
            raise ValueError(f"无法生成合法的工作表名称: {value}")
        data = group.reset_index(drop=True)
        if rule is not None and not rule.is_empty():
            data = dp.apply_formatting_rule(data, rule)
        file_name = make_file_name(sheet_name, used_files)
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        exported.append({
            "fileName": file_name,
            "sheetName": sheet_name,
            "filePath": os.path.abspath(path),
            "rowCount": len(data),
        })
    return exported
