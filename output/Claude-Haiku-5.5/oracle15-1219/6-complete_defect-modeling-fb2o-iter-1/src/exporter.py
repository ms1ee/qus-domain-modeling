"""Rule-based splitting by field values and Excel / text export."""
import os
import re

import pandas as pd

from data_processor import apply_formatting_rule
from models import OutputFile

MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "空值"
_SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|]')


def is_legal_sheet_name(name):
    """Check whether a value can be used directly as an Excel worksheet name."""
    if not isinstance(name, str) or not name:
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _SHEET_INVALID.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(label):
    """Convert an arbitrary label into a legal Excel worksheet name."""
    name = _SHEET_INVALID.sub("_", str(label)).strip().strip("'").strip()
    if not name:
        name = EMPTY_LABEL
    return name[:MAX_SHEET_NAME_LENGTH]


def _unique_name(name, used):
    lowered = {u.lower() for u in used}
    if name.lower() not in lowered:
        return name
    index = 2
    while True:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        if candidate.lower() not in lowered:
            return candidate
        index += 1


def resolve_sheet_name(label, used):
    """Return (worksheet_name, renamed_flag) for a label given already used names."""
    lowered = {u.lower() for u in used}
    if is_legal_sheet_name(label) and label.lower() not in lowered:
        return label, False
    return _unique_name(sanitize_sheet_name(label), used), True


def split_by_field(df, field):
    """Split the DataFrame by the distinct values of field."""
    if field not in df.columns:
        raise ValueError(f"字段“{field}”不存在。")
    column = df[field]
    groups = []
    used = []
    for value in pd.unique(column):
        if pd.isna(value):
            mask = column.isna()
            label = EMPTY_LABEL
        else:
            mask = column == value
            label = str(value)
        sheet, renamed = resolve_sheet_name(label, used)
        used.append(sheet)
        groups.append({
            "label": label,
            "worksheetName": sheet,
            "renamed": renamed,
            "data": df[mask].copy(),
        })
    return groups


def _unique_file_name(name, used_files):
    lowered = {f.lower() for f in used_files}
    if name.lower() not in lowered:
        return name
    stem, ext = os.path.splitext(name)
    index = 2
    while True:
        candidate = f"{stem}_{index}{ext}"
        if candidate.lower() not in lowered:
            return candidate
        index += 1


def export_split_workbooks(df, field, output_dir, rule=None):
    """Split by field and write one independent Excel file per value.

    Each file uses the (legal) field value as its worksheet name.
    If rule is given and not empty, formatting rules are applied before export.
    """
    if not output_dir:
        raise ValueError("输出目录不能为空。")
    if os.path.exists(output_dir) and not os.path.isdir(output_dir):
        raise ValueError("输出路径不是一个目录。")
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field)
    outputs = []
    used_files = []
    for group in groups:
        data = group["data"]
        if rule is not None and not rule.is_empty():
            data = apply_formatting_rule(data, rule)
        safe_label = _FILE_INVALID.sub("_", group["label"])[:100]
        file_name = _unique_file_name(f"{safe_label}.xlsx", used_files)
        used_files.append(file_name)
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=group["worksheetName"], index=False)
        outputs.append(OutputFile(fileName=os.path.abspath(path), worksheetName=group["worksheetName"]))
    return outputs


def export_dataframe(df, path, sheet_name="数据"):
    """Export a DataFrame to an Excel file; returns the absolute saved path."""
    if not path or not str(path).strip():
        raise ValueError("导出路径不能为空。")
    path = str(path).strip().strip('"').strip("'")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return os.path.abspath(path)
