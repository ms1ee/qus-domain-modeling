"""Dataset splitting and Excel export."""

import os
import re

import pandas as pd

import data_processor as dp

_SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
_FILENAME_INVALID = re.compile(r'[\\/:*?"<>|\[\]]')
MAX_SHEET_LENGTH = 31


def sanitize_sheet_name(value) -> str:
    """Turn a field value into a legal Excel worksheet name."""
    text = "缺失值" if pd.isna(value) else str(value)
    text = _SHEET_INVALID.sub("_", text).strip().strip("'")
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_LENGTH]


def is_valid_sheet_name(name) -> bool:
    if not isinstance(name, str) or not name or len(name) > MAX_SHEET_LENGTH:
        return False
    if _SHEET_INVALID.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def export_dataframe(df, file_path, sheet_name="数据") -> str:
    """Export a DataFrame to an Excel file with a single worksheet."""
    if not file_path.lower().endswith(".xlsx"):
        file_path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    sheet = sanitize_sheet_name(sheet_name)
    if not is_valid_sheet_name(sheet):
        raise ValueError("工作表名称不合法。")
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet, index=False)
    return file_path


def split_and_export(df, split_field, export_folder, rule=None):
    """Split df by the values of split_field and export each part to its own Excel file.

    Each value becomes the worksheet name (after legality checks). Returns a list of
    (file_path, sheet_name) tuples. An optional FormattingRule is applied when given.
    """
    if split_field not in df.columns:
        raise ValueError(f"字段不存在：{split_field}")
    if not export_folder:
        raise ValueError("导出文件夹不能为空。")
    os.makedirs(export_folder, exist_ok=True)
    exported = []
    used_names = set()
    for value, group in df.groupby(split_field, sort=False, dropna=False, observed=True):
        if group.empty:
            continue
        sheet_name = sanitize_sheet_name(value)
        base = _FILENAME_INVALID.sub("_", sheet_name)
        candidate = base
        counter = 2
        while candidate.lower() in used_names:
            candidate = f"{base}_{counter}"
            counter += 1
        used_names.add(candidate.lower())
        part = group.reset_index(drop=True)
        if rule is not None:
            part = dp.apply_formatting_rule(part, rule)
        file_path = os.path.join(export_folder, f"{candidate}.xlsx")
        export_dataframe(part, file_path, sheet_name)
        exported.append((file_path, sheet_name))
    return exported
