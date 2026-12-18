"""Data splitting by field values and Excel export."""
import os
import re

import pandas as pd

MAX_SHEET_LENGTH = 31
EMPTY_LABEL = "空值"
INVALID_SHEET_PATTERN = re.compile(r"[\\/?*\[\]:]")
INVALID_FILE_PATTERN = re.compile(r'[\\/:*?"<>|]')


def value_label(value):
    if value is None:
        return EMPTY_LABEL
    try:
        if pd.isna(value):
            return EMPTY_LABEL
    except (TypeError, ValueError):
        pass
    return str(value)


def sanitize_sheet_name(name):
    """Make a legal Excel worksheet name (no []:*?/\\, max 31 chars, not 'History')."""
    cleaned = INVALID_SHEET_PATTERN.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = EMPTY_LABEL
    cleaned = cleaned[:MAX_SHEET_LENGTH]
    if cleaned.lower() == "history":
        cleaned = "History_"
    return cleaned


def sanitize_file_name(name, max_length=100):
    cleaned = INVALID_FILE_PATTERN.sub("_", str(name)).strip().strip(".")
    if not cleaned:
        cleaned = EMPTY_LABEL
    return cleaned[:max_length]


def split_by_column(df, column):
    """Split df by the values of column; returns dict label -> DataFrame."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = {}
    for value, group in df.groupby(column, dropna=False, sort=False):
        label = value_label(value)
        if label in result:
            result[label] = pd.concat([result[label], group])
        else:
            result[label] = group.copy()
    return result


def export_split(df, column, output_dir, base_name="拆分结果", formatter=None):
    """Export one Excel file per distinct value of column.

    Each file contains one worksheet named after the (sanitized) field value.
    formatter, if given, is a callable DataFrame -> DataFrame applied before export.
    Returns the list of written file paths.
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_column(df, column)
    paths = []
    used = set()
    for label, subset in groups.items():
        data = formatter(subset) if formatter else subset
        data = data.reset_index(drop=True)
        stem = f"{sanitize_file_name(base_name)}_{sanitize_file_name(label)}"
        path = os.path.join(output_dir, stem + ".xlsx")
        counter = 1
        while path.lower() in used:
            path = os.path.join(output_dir, f"{stem}_{counter}.xlsx")
            counter += 1
        used.add(path.lower())
        sheet = sanitize_sheet_name(label)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_dataframe(df, path):
    """Export a DataFrame to .xlsx (default) or .csv."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if os.path.splitext(path)[1].lower() == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="数据", index=False)
    return path
