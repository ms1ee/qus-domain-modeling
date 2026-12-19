"""Dataset splitting by categorical field and Excel export."""

import os
import re

import pandas as pd

from data_processor import apply_formatting_rules, value_to_text

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100
EMPTY_LABEL = "空值"
DEFAULT_SHEET_NAME = "数据"


def sanitize_sheet_name(name, used_names=()):
    """Make a legal, unique Excel worksheet name (max 31 chars, no []:*?/\\)."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    used_lower = {n.lower() for n in used_names}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name):
    """Make a legal file name from a field value."""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip(" .")
    return (text or "数据")[:MAX_FILE_NAME_LENGTH]


def split_by_field(df, field_name):
    """Split df by the values of `field_name`. Returns dict label -> DataFrame."""
    if df is None:
        raise ValueError("没有可拆分的数据。")
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    labels = df[field_name].map(lambda v: value_to_text(v) or EMPTY_LABEL)
    groups = {}
    for label, group in df.groupby(labels, sort=False):
        groups[str(label)] = group.copy()
    return groups


def write_excel(df, path, sheet_name=DEFAULT_SHEET_NAME):
    """Write a DataFrame to an .xlsx file with one worksheet."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_dataframe(df, path, sheet_name=DEFAULT_SHEET_NAME, rules=None):
    """Export the whole DataFrame, optionally applying formatting rules first."""
    if df is None:
        raise ValueError("没有可导出的数据。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    data = apply_formatting_rules(df, rules) if rules else df
    return write_excel(data, path, sanitize_sheet_name(sheet_name))


def export_split_files(df, field_name, output_dir, rules=None):
    """Split by field value and write one independent Excel file per value.

    The legal field value is used as the worksheet name and (sanitized) as the
    file name. Returns the list of written file paths.
    """
    groups = split_by_field(df, field_name)
    os.makedirs(output_dir, exist_ok=True)

    paths = []
    used_files = set()
    for label, group in groups.items():
        sheet_name = sanitize_sheet_name(label)
        data = apply_formatting_rules(group, rules) if rules else group

        base = sanitize_file_name(label)
        candidate = base
        index = 1
        while candidate.lower() in used_files:
            candidate = f"{base}_{index}"
            index += 1
        used_files.add(candidate.lower())

        path = os.path.join(output_dir, f"{candidate}.xlsx")
        write_excel(data, path, sheet_name)
        paths.append(path)
    return paths
