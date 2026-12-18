"""Rule-based data splitting and Excel export."""

import os
import re

import pandas as pd


SHEET_MAX_LENGTH = 31
_SHEET_INVALID = re.compile(r"[\\/?*\[\]:]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _display_text(value):
    if value is None or pd.isna(value):
        return "空值"
    return str(value)


def sanitize_sheet_name(name, used=None):
    """Turn a field value into a legal Excel worksheet name (unique when used is given)."""
    text = _SHEET_INVALID.sub("_", _display_text(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:SHEET_MAX_LENGTH]
    if used is None:
        return text
    candidate = text
    index = 2
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = text[:SHEET_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def sanitize_file_name(name, used=None):
    """Turn a field value into a legal file name (unique when used is given)."""
    text = _FILE_INVALID.sub("_", _display_text(name)).strip(" .")[:100]
    if not text:
        text = "文件"
    if used is None:
        return text
    candidate = text
    index = 2
    while candidate.lower() in used:
        candidate = f"{text}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def ensure_parent_dir(path):
    """Create the parent directory of path when it does not exist."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def split_by_column(df, column):
    """Split df into groups keyed by the values of column. Returns an ordered dict {value_text: DataFrame}."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")
    groups = {}
    for value, part in df.groupby(column, sort=False, dropna=False):
        key = _display_text(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], part])
        else:
            groups[key] = part.copy()
    return groups


def export_split(df, column, out_dir, mode="files", formatter=None):
    """
    Split df by column and export.

    mode "files": one independent Excel file per value; each file's worksheet is named by the value.
    mode "sheets": one Excel file whose worksheets are named by the values.
    formatter: optional callable applied to each group before writing.
    Returns the list of created file paths.
    """
    if mode not in ("files", "sheets"):
        raise ValueError("导出方式必须为 files 或 sheets")
    groups = split_by_column(df, column)
    os.makedirs(out_dir, exist_ok=True)
    created = []

    if mode == "files":
        used_files = set()
        for key, part in groups.items():
            data = formatter(part) if formatter else part
            file_base = sanitize_file_name(key, used_files)
            path = os.path.join(out_dir, file_base + ".xlsx")
            sheet = sanitize_sheet_name(key)
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                data.to_excel(writer, sheet_name=sheet, index=False)
            created.append(path)
    else:
        path = os.path.join(out_dir, "split_result.xlsx")
        used_sheets = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, part in groups.items():
                data = formatter(part) if formatter else part
                sheet = sanitize_sheet_name(key, used_sheets)
                data.to_excel(writer, sheet_name=sheet, index=False)
        created.append(path)
    return created


def save_dataframe(df, path):
    """Save a DataFrame to .xlsx or .csv."""
    ext = os.path.splitext(path)[1].lower()
    ensure_parent_dir(path)
    if ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    elif ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式")
    return path
