"""Dataset splitting by field values and Excel export with legal sheet names."""

import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31
NULL_GROUP_NAME = "空值"


def is_legal_sheet_name(name):
    """Check whether a value can be used directly as an Excel worksheet name."""
    text = str(name)
    return (
        0 < len(text) <= MAX_SHEET_NAME_LENGTH
        and INVALID_SHEET_CHARS.search(text) is None
        and not text.startswith("'")
        and not text.endswith("'")
    )


def sanitize_sheet_name(name, used_names=()):
    """Convert a field value into a legal, unique worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    used = {u.lower() for u in used_names}
    candidate = text
    counter = 1
    while candidate.lower() in used:
        suffix = f"_{counter}"
        candidate = text[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_file_name(name):
    """Convert a field value into a legal file name (without extension)."""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return text or "未命名"


def split_dataset(df, field_name):
    """Split df by the values of field_name. Returns dict {value text: DataFrame}."""
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    keys = df[field_name].map(lambda v: NULL_GROUP_NAME if pd.isna(v) else str(v))
    groups = {}
    for value in keys.unique():
        groups[value] = df[keys == value].reset_index(drop=True)
    return groups


def export_split_files(df, field_name, output_dir, format_rule=None, mapping=None):
    """Export each group of the split as an independent Excel file.

    Returns a list of dicts with keys: value, sheetName, filePath, rowCount.
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_dataset(df, field_name)
    results = []
    used_files = set()
    for value, part in groups.items():
        if format_rule is not None:
            part = format_rule.apply(part, mapping=mapping)
        sheet_name = sanitize_sheet_name(value)
        base = sanitize_file_name(value)
        file_name = base
        counter = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{counter}"
            counter += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, f"{file_name}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet_name, index=False)
        results.append({
            "value": value,
            "sheetName": sheet_name,
            "filePath": os.path.abspath(path),
            "rowCount": len(part),
        })
    return results
