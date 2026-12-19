"""Data splitting and Excel export."""
import os
import re

import pandas as pd

from data_processor import apply_format_rules, to_text

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def check_sheet_name(name):
    """Check whether a value can be used as an Excel worksheet name. Returns (ok, reason)."""
    text = to_text(name)
    if text.strip() == "":
        return False, "名称为空"
    if text.lower() == "nan":
        return False, "值为缺失值（NaN）"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    if _INVALID_SHEET_CHARS.search(text):
        return False, "包含非法字符 \\ / * ? : [ ]"
    if text.startswith("'") or text.endswith("'"):
        return False, "不能以单引号开头或结尾"
    return True, "合法"


def sanitize_sheet_name(value, used=None):
    """Turn a value into a legal, unique worksheet name."""
    text = _INVALID_SHEET_CHARS.sub("_", to_text(value)).strip().strip("'")
    if text == "" or text.lower() == "nan":
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    if used is not None:
        index = 1
        taken = {u.lower() for u in used}
        while candidate.lower() in taken:
            suffix = f"_{index}"
            candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
            index += 1
        used.add(candidate)
    return candidate


def sanitize_filename(value):
    text = _INVALID_FILE_CHARS.sub("_", to_text(value)).strip("._")
    if not text:
        text = "data"
    return text[:100]


def _ensure_parent_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def split_by_column(df, column):
    """Split the dataset by distinct non-missing values of a field. Returns dict value_text -> DataFrame."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    valid = df[column].notna()
    keys = df[column].map(to_text)
    groups = {}
    for key in keys[valid].unique():
        groups[key] = df.loc[valid & (keys == key)].copy()
    return groups


def export_df(df, path, sheet_name="Sheet1", rules=None):
    """Export a single DataFrame to an Excel file, optionally applying formatting rules."""
    data = apply_format_rules(df, rules) if rules else df
    _ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split(groups, output_dir, rules=None):
    """Write each group to an independent Excel file; the worksheet is named after the value.

    Returns a list of dicts describing each written file.
    """
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    results = []
    for value, sub in groups.items():
        sheet = sanitize_sheet_name(value)
        base = sanitize_filename(value)
        file_name = base + ".xlsx"
        index = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{index}.xlsx"
            index += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, file_name)
        export_df(sub, path, sheet_name=sheet, rules=rules)
        results.append({
            "取值": value,
            "工作表名": sheet,
            "文件": path,
            "记录数": len(sub),
            "名称是否调整": sheet != to_text(value),
        })
    return results


def export_tables(tables, path, rules=None):
    """Export several named DataFrames as sheets of one Excel file."""
    if not tables:
        raise ValueError("没有可导出的表格数据。")
    _ensure_parent_dir(path)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, table in tables.items():
            data = apply_format_rules(table, rules) if rules else table
            sheet = sanitize_sheet_name(name, used)
            data.to_excel(writer, sheet_name=sheet, index=False)
    return path
