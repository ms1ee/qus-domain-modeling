"""Dataset splitting by categorical values and Excel export with optional formatting."""

import os
import re
from dataclasses import dataclass

import pandas as pd

from analysis import require_column
from formatting import apply_formatting_rule

INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


@dataclass
class ExportFile:
    file_path: str
    applied_formatting: bool


def sanitize_name(value, used, max_len=31):
    """Turn a field value into a legal Excel sheet/file name, unique within 'used' (lowercase set)."""
    name = INVALID_NAME_CHARS.sub("_", str(value)).strip().strip("'")
    name = name[:max_len] or "Sheet"
    candidate = name
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = name[:max_len - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def split_and_export(df, split_column, output_dir, rule=None):
    """
    Split df by distinct non-missing values of split_column.
    Each value produces an independent Excel file (named by the value) whose worksheet is named by the value.
    If rule is given, the FormattingRule is applied to the exported data.
    """
    require_column(df, split_column)
    data = apply_formatting_rule(df, rule) if rule is not None else df
    applied = rule is not None
    values = pd.unique(data[split_column].dropna())
    if len(values) == 0:
        raise ValueError("拆分字段没有有效的值，无法拆分。")
    os.makedirs(output_dir, exist_ok=True)
    used_sheet = set()
    used_file = set()
    results = []
    for value in values:
        subset = data[data[split_column] == value]
        sheet_name = sanitize_name(value, used_sheet, max_len=31)
        file_base = sanitize_name(value, used_file, max_len=100)
        path = os.path.join(output_dir, f"{file_base}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            subset.to_excel(writer, sheet_name=sheet_name, index=False)
        results.append(ExportFile(file_path=path, applied_formatting=applied))
    return results


def export_dataframe(df, file_path, rule=None):
    """Export a DataFrame to an Excel file, optionally applying a FormattingRule."""
    path = file_path if file_path.lower().endswith(".xlsx") else file_path + ".xlsx"
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    applied = rule is not None
    data = apply_formatting_rule(df, rule) if applied else df
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name="数据", index=False)
    return ExportFile(file_path=path, applied_formatting=applied)
