"""Data splitting and export (Excel and CSV)."""

import os
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set

import pandas as pd

from src.config import SHEET_NAME_MAX_LENGTH

_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


@dataclass
class ExportFile:
    file_path: str
    format: str
    worksheet_name: str


def sanitize_sheet_name(value, used: Set[str]) -> str:
    """Return a legal, unique Excel worksheet name derived from value."""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip("'")
    name = name[:SHEET_NAME_MAX_LENGTH].strip() or "Sheet"
    candidate = name
    index = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_file_name(value) -> str:
    cleaned = _INVALID_FILE_CHARS.sub("_", str(value)).strip("_")
    return cleaned[:100] or "unnamed"


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split a DataFrame by the distinct non-missing values of a field."""
    if field not in df.columns:
        raise KeyError(f"字段不存在: {field}")
    valid = df[df[field].notna()]
    groups: Dict[str, pd.DataFrame] = {}
    for value, subset in valid.groupby(field, sort=True):
        groups[str(value)] = subset.reset_index(drop=True)
    return groups


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str, base_name: str,
                       formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                       ) -> List[ExportFile]:
    """One independent Excel file per split value; the worksheet name is the legal value."""
    if not groups:
        raise ValueError("没有可导出的拆分数据。")
    os.makedirs(out_dir, exist_ok=True)
    results: List[ExportFile] = []
    for key, data in groups.items():
        if formatter is not None:
            data = formatter(data)
        file_path = os.path.join(out_dir, f"{sanitize_file_name(base_name)}_{sanitize_file_name(key)}.xlsx")
        sheet = sanitize_sheet_name(key, set())
        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append(ExportFile(os.path.abspath(file_path), "xlsx", sheet))
    return results


def export_split_workbook(groups: Dict[str, pd.DataFrame], file_path: str,
                          formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                          ) -> List[ExportFile]:
    """One Excel workbook with one worksheet per split value."""
    if not groups:
        raise ValueError("没有可导出的拆分数据。")
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    used: Set[str] = set()
    results: List[ExportFile] = []
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        for key, data in groups.items():
            if formatter is not None:
                data = formatter(data)
            sheet = sanitize_sheet_name(key, used)
            data.to_excel(writer, sheet_name=sheet, index=False)
            results.append(ExportFile(os.path.abspath(file_path), "xlsx", sheet))
    return results


def export_split_csv(groups: Dict[str, pd.DataFrame], out_dir: str, base_name: str,
                     sep: str = ",", encoding: str = "utf-8-sig",
                     formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                     ) -> List[ExportFile]:
    """Batch export each split group to a CSV file."""
    if not groups:
        raise ValueError("没有可导出的拆分数据。")
    os.makedirs(out_dir, exist_ok=True)
    results: List[ExportFile] = []
    for key, data in groups.items():
        if formatter is not None:
            data = formatter(data)
        file_path = os.path.join(out_dir, f"{sanitize_file_name(base_name)}_{sanitize_file_name(key)}.csv")
        data.to_csv(file_path, index=False, sep=sep, encoding=encoding)
        results.append(ExportFile(os.path.abspath(file_path), "csv", ""))
    return results
