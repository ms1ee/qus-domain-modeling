"""Excel / mapping-table input and output helpers."""
from __future__ import annotations

import os
import re

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def validate_excel_path(path):
    """Validate an Excel file path and return its absolute form."""
    if not path or not path.strip():
        raise ValueError("文件路径不能为空")
    path = path.strip().strip('"')
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件")
    return os.path.abspath(path)


def list_sheet_names(path):
    """Return the list of worksheet names contained in an Excel file."""
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库") from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def read_sheets(path, sheet_names):
    """Read the given worksheets; returns dict {sheet_name: DataFrame}."""
    result = {}
    for name in sheet_names:
        frame = pd.read_excel(path, sheet_name=name)
        frame.columns = [str(c).strip() for c in frame.columns]
        frame = frame.dropna(how="all").reset_index(drop=True)
        result[str(name)] = frame
    return result


def _read_text_table(path):
    try:
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, encoding="gbk")


def read_mapping_table(path):
    """Read an enumeration mapping table (first column: original value,
    second column: new value). Returns dict {str(original): new_value}."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        frame = _read_text_table(path)
    elif ext in SUPPORTED_EXTENSIONS:
        frame = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式")
    if frame.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）")
    mapping = {}
    for key, value in zip(frame.iloc[:, 0], frame.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else value
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系")
    return mapping


def sanitize_sheet_name(value, used=None):
    """Turn an arbitrary value into a legal Excel worksheet name.

    Invalid characters are replaced, the length is limited to 31, empty values
    become '空值' and, if `used` (a set) is given, duplicates are made unique.
    """
    if value is None or pd.isna(value):
        text = "空值"
    else:
        text = str(value)
    text = INVALID_SHEET_CHARS.sub("_", text).strip().strip("'")
    if not text:
        text = "未命名"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if used is None:
        return text
    candidate = text
    index = 1
    lowered = {name.lower() for name in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def save_workbook(sheets, path):
    """Save {sheet_name: DataFrame} into an Excel file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        used = set()
        for name, frame in sheets.items():
            sheet_name = sanitize_sheet_name(name, used)
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
    return os.path.abspath(path)
