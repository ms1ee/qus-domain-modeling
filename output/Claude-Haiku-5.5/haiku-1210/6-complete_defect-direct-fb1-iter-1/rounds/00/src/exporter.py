"""Rule-based dataset splitting and Excel export."""
from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional, Set

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_SHEET_INVALID = re.compile(r"[\\/?*\[\]:]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_sheet_name(value: object, used: Set[str]) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    name = _SHEET_INVALID.sub("_", str(value)).strip().strip("'").strip()
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def _sanitize_file_name(value: object) -> str:
    name = _FILE_INVALID.sub("_", str(value)).strip().strip(".")
    if not name:
        name = "group"
    return name[:100]


def _unique_file_base(base: str, used: Set[str]) -> str:
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split a DataFrame by the values of a categorical field (missing values are skipped)."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    work = df[df[column].notna()]
    groups: Dict[str, pd.DataFrame] = {}
    for key, part in work.groupby(column, sort=False):
        label = str(key)
        if label in groups:
            raise ValueError(f"字段取值转换为文本后出现重复: {label}")
        groups[label] = part.copy()
    return groups


def export_split(
    df: pd.DataFrame,
    column: str,
    output_dir: str,
    formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None,
) -> List[str]:
    """Split by `column` and write one independent Excel file per value.

    Each file contains one worksheet whose name is the legal form of the value.
    `formatter` (optional) is applied to every group before writing.
    Returns the list of written file paths.
    """
    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法导出")
    os.makedirs(output_dir, exist_ok=True)
    written: List[str] = []
    used_files: Set[str] = set()
    for key, part in groups.items():
        data = formatter(part) if formatter is not None else part
        base = _unique_file_base(_sanitize_file_name(key), used_files)
        path = os.path.join(output_dir, base + ".xlsx")
        sheet_name = sanitize_sheet_name(key, set())
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        written.append(os.path.abspath(path))
    return written
