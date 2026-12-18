"""Dataset splitting by a categorical field and Excel export."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd

from analysis import ensure_column
from data_processor import apply_format_rules

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')

EXPORT_MODES = {
    "multi_sheet": "单文件多工作表",
    "separate": "每组独立文件",
}


def key_to_text(value) -> str:
    """Text form of a group key (integers without trailing .0)."""
    if pd.isna(value):
        return "空值"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def check_sheet_name(name) -> Tuple[bool, str]:
    """Check whether a value can be used directly as an Excel worksheet name."""
    text = str(name)
    problems = []
    if not text.strip():
        problems.append("名称为空")
    if _INVALID_SHEET_CHARS.search(text):
        problems.append("包含非法字符 []:*?/\\")
    if len(text) > MAX_SHEET_NAME_LENGTH:
        problems.append(f"长度超过{MAX_SHEET_NAME_LENGTH}个字符")
    if text.startswith("'") or text.endswith("'"):
        problems.append("不能以单引号开头或结尾")
    if problems:
        return False, "；".join(problems)
    return True, "合法"


def make_sheet_name(name, used: Set[str]) -> str:
    """Create a legal, unique worksheet name from a value and register it in used."""
    text = _INVALID_SHEET_CHARS.sub("_", key_to_text(name)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    index = 2
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split a DataFrame by the values of a categorical field (empty values are skipped)."""
    ensure_column(df, column)
    valid = df[column].notna()
    labels = df.loc[valid, column].map(key_to_text)
    groups: Dict[str, pd.DataFrame] = {}
    for key, part in df.loc[valid].groupby(labels, sort=False):
        groups[str(key)] = part.copy()
    return groups


def _unique_filename(base: str, used: Set[str]) -> str:
    name = f"{base}.xlsx"
    index = 2
    while name.lower() in used:
        name = f"{base}_{index}.xlsx"
        index += 1
    used.add(name.lower())
    return name


def export_split(df: pd.DataFrame, split_column: str, output_path: str,
                 mode: str = "multi_sheet", rules: Optional[List[dict]] = None) -> List[dict]:
    """Split the data by split_column and export it.

    mode="multi_sheet": output_path is an .xlsx file; each group becomes a worksheet.
    mode="separate": output_path is a directory; each group becomes an independent .xlsx file.
    rules: optional formatting rules applied before splitting.
    Returns a report list of dicts describing each exported group.
    """
    ensure_column(df, split_column)
    if mode not in EXPORT_MODES:
        raise ValueError("导出方式必须为 multi_sheet 或 separate")

    work = apply_format_rules(df, rules) if rules else df
    groups = split_by_column(work, split_column)
    if not groups:
        raise ValueError("拆分字段没有有效值，无法导出")

    report: List[dict] = []
    if mode == "multi_sheet":
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        used_sheets: Set[str] = set()
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for key, part in groups.items():
                sheet = make_sheet_name(key, used_sheets)
                part.to_excel(writer, sheet_name=sheet, index=False)
                report.append({
                    "原始值": key,
                    "工作表": sheet,
                    "行数": len(part),
                    "文件": os.path.abspath(output_path),
                    "是否修正": sheet != key,
                })
    else:
        os.makedirs(output_path, exist_ok=True)
        used_files: Set[str] = set()
        for key, part in groups.items():
            base = _INVALID_FILE_CHARS.sub("_", key).strip() or "未命名"
            filename = _unique_filename(base, used_files)
            full_path = os.path.join(output_path, filename)
            sheet = make_sheet_name(key, set())
            with pd.ExcelWriter(full_path, engine="openpyxl") as writer:
                part.to_excel(writer, sheet_name=sheet, index=False)
            report.append({
                "原始值": key,
                "工作表": sheet,
                "行数": len(part),
                "文件": full_path,
                "是否修正": sheet != key,
            })
    return report
