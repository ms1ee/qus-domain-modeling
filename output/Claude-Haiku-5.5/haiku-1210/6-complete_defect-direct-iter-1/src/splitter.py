"""Rule-based dataset splitting and Excel export."""
import os
import re

import pandas as pd

from . import data_processor as dp
from .data_io import unique_sheet_name

INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_filename(name):
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(name)).strip(" .")
    return cleaned[:100] or "empty"


def split_by_column(df, column):
    """Split a DataFrame by the distinct values of `column`. Returns dict value(str) -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    groups = {}
    for value, group in df.groupby(column, sort=False, dropna=True, observed=True):
        groups[str(value)] = group.reset_index(drop=True)
    return groups


def export_split(df, column, output_dir, apply_rules=None):
    """Export each group to an independent Excel file.

    File name and worksheet name are derived from the field value (legal Excel names).
    apply_rules: optional list of formatting rules applied to each group before export.
    Returns the list of written absolute file paths.
    """
    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法导出。")
    os.makedirs(output_dir, exist_ok=True)
    written = []
    used_files = set()
    used_sheets = set()
    for value, subset in groups.items():
        if apply_rules:
            subset = dp.apply_format_rules(subset, apply_rules)
        base = sanitize_filename(value)
        filename = f"{base}.xlsx"
        index = 1
        while filename.lower() in used_files:
            filename = f"{base}_{index}.xlsx"
            index += 1
        used_files.add(filename.lower())
        sheet = unique_sheet_name(value, used_sheets)
        path = os.path.join(output_dir, filename)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            subset.to_excel(writer, sheet_name=sheet, index=False)
        written.append(os.path.abspath(path))
    return written
