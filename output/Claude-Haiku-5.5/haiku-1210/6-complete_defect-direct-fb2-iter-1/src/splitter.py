"""Rule-based dataset splitting and Excel export."""
import os
from typing import Dict, Iterable, List, Optional, Set

import pandas as pd

from src.data_processor import apply_format_rules, check_column

INVALID_SHEET_CHARS = set("[]:*?/\\")
MAX_SHEET_NAME_LENGTH = 31
INVALID_FILENAME_CHARS = '<>:"/\\|?*'
MAX_FILENAME_LENGTH = 100
EMPTY_KEY_LABEL = "空值"
EXPORT_MODES = ("files", "workbook")


def _key_text(value) -> str:
    if pd.isna(value):
        return EMPTY_KEY_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the distinct values of a categorical field."""
    check_column(df, column)
    keys = df[column].map(_key_text)
    groups: Dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def is_valid_sheet_name(name: str) -> bool:
    """Check whether a name is a legal Excel worksheet name."""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if any(ch in INVALID_SHEET_CHARS for ch in name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(name, used: Optional[Set[str]] = None) -> str:
    """Turn any value into a legal, unique Excel worksheet name."""
    if used is None:
        used = set()
    text = "".join("_" if ch in INVALID_SHEET_CHARS else ch for ch in str(name))
    text = text.strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    counter = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    used.add(candidate)
    return candidate


def sanitize_filename(name) -> str:
    """Turn any value into a safe file name (without extension)."""
    text = "".join("_" if ch in INVALID_FILENAME_CHARS else ch for ch in str(name))
    text = text.strip().strip(".")
    if not text:
        text = "未命名"
    return text[:MAX_FILENAME_LENGTH]


def _unique_path(directory: str, base: str, ext: str, used: Set[str]) -> str:
    candidate = base
    counter = 1
    while candidate.lower() in used:
        candidate = f"{base}_{counter}"
        counter += 1
    used.add(candidate.lower())
    return os.path.join(directory, candidate + ext)


def export_split(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                 mode: str = "files", rules: Optional[Iterable[dict]] = None) -> List[str]:
    """Export split groups.

    mode 'files': one independent Excel file per group, sheet named by the group value.
    mode 'workbook': one Excel file with one worksheet per group.
    Returns the list of written file paths.
    """
    if mode not in EXPORT_MODES:
        raise ValueError(f"不支持的导出方式: {mode}")
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    os.makedirs(output_dir, exist_ok=True)
    rules_list = list(rules) if rules else None
    paths: List[str] = []

    if mode == "files":
        used_names: Set[str] = set()
        for key, data in groups.items():
            out = apply_format_rules(data, rules_list) if rules_list else data
            path = _unique_path(output_dir, sanitize_filename(f"{base_name}_{key}"),
                                ".xlsx", used_names)
            sheet = sanitize_sheet_name(key)
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                out.to_excel(writer, sheet_name=sheet, index=False)
            paths.append(path)
    else:
        path = os.path.join(output_dir, sanitize_filename(base_name) + ".xlsx")
        used_sheets: Set[str] = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, data in groups.items():
                out = apply_format_rules(data, rules_list) if rules_list else data
                sheet = sanitize_sheet_name(key, used_sheets)
                out.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_dataframe(df: pd.DataFrame, path: str, sheet_name: str = "数据",
                     rules: Optional[Iterable[dict]] = None) -> str:
    """Export one DataFrame to an Excel file, optionally applying format rules."""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    rules_list = list(rules) if rules else None
    out = apply_format_rules(df, rules_list) if rules_list else df
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
