"""Dataset splitting by field values and independent Excel file export."""
import os
import re

import pandas as pd

from .data_processor import FormattingRule, apply_formatting_rule

MAX_SHEET_NAME = 31
EMPTY_LABEL = "缺失值"
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n]')


def legal_sheet_name(value, used=None) -> str:
    """Convert a value into a legal, unique Excel worksheet name."""
    used = used if used is not None else set()
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME]
    base = name
    counter = 1
    lowered = {u.lower() for u in used}
    while name.lower() in lowered:
        suffix = f"_{counter}"
        name = base[:MAX_SHEET_NAME - len(suffix)] + suffix
        counter += 1
    used.add(name)
    return name


def safe_file_name(value) -> str:
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip()
    return name[:100] or "unnamed"


def split_by_field(df: pd.DataFrame, field: str) -> dict:
    """Split df into {value_label: sub_DataFrame} by the values of field."""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: EMPTY_LABEL if pd.isna(v) else str(v))
    groups = {}
    for key, sub in df.groupby(keys, sort=False):
        groups[str(key)] = sub
    return groups


def export_split(df: pd.DataFrame, field: str, out_dir: str, rule: FormattingRule = None) -> list:
    """Export each field value group as an independent Excel file.

    The worksheet inside each file is named with the legal field value.
    Returns a list of dicts: fileName, sheetName, rowCount.
    """
    groups = split_by_field(df, field)
    os.makedirs(out_dir, exist_ok=True)
    used_files = set()
    results = []
    for value, sub in groups.items():
        data = apply_formatting_rule(sub, rule) if rule is not None else sub.copy()
        sheet = legal_sheet_name(value)
        base = safe_file_name(value)
        file_name = base
        counter = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{counter}"
            counter += 1
        used_files.add(file_name.lower())
        path = os.path.join(out_dir, f"{file_name}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"fileName": path, "sheetName": sheet, "rowCount": int(len(data))})
    return results
