"""Data splitting and export: legal sheet names, split Excel files, batch CSV."""

import codecs
import os
import re

import pandas as pd

from formatting import apply_formatting_rule

MAX_SHEET_NAME_LENGTH = 31
UNKNOWN_KEY = "未知"
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def is_legal_sheet_name(name):
    """Check whether a value can be used directly as an Excel worksheet name."""
    if not isinstance(name, str):
        return False
    if not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def to_legal_sheet_name(name, used=None):
    """Return name if legal (and unique), otherwise a sanitized legal name."""
    used_lower = {str(u).lower() for u in (used or ())}
    if is_legal_sheet_name(name) and name.lower() not in used_lower:
        return name
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    text = (text or "Sheet")[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    counter = 2
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return candidate


def _safe_filename(text):
    cleaned = _INVALID_FILE_CHARS.sub("_", str(text)).strip("_.")
    return (cleaned or "未命名")[:80]


def _unique_path(directory, filename, used):
    stem, ext = os.path.splitext(filename)
    candidate = filename
    counter = 2
    while candidate.lower() in used:
        candidate = f"{stem}_{counter}{ext}"
        counter += 1
    used.add(candidate.lower())
    return os.path.join(directory, candidate)


def split_by_field(df, field):
    """Split df by the values of a field. Returns dict: legal key -> DataFrame."""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    groups = {}
    for value, group in df.groupby(field, sort=False, dropna=False):
        key = UNKNOWN_KEY if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], group])
        else:
            groups[key] = group
    return {k: v.reset_index(drop=True) for k, v in groups.items()}


def export_split_excel(df, field, output_dir, base_name, rule=None):
    """Split df by field values and write one Excel file per value.
    Each file's worksheet is named by the (legal) field value."""
    groups = split_by_field(df, field)
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    results = []
    for key, group in groups.items():
        data = apply_formatting_rule(group, rule) if rule is not None else group
        sheet = to_legal_sheet_name(key)
        filename = f"{_safe_filename(base_name)}_{_safe_filename(key)}.xlsx"
        path = _unique_path(output_dir, filename, used_files)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append({
            "filePath": path,
            "format": "xlsx",
            "splitValue": key,
            "sheetName": sheet,
            "adjusted": sheet != key,
        })
    return results


def export_csv(sheets, output_dir, delimiter, encoding, base_name, rule=None):
    """Batch export DataFrames (dict name -> DataFrame) to CSV files."""
    if not sheets:
        raise ValueError("没有可导出的数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    results = []
    for name, df in sheets.items():
        data = apply_formatting_rule(df, rule) if rule is not None else df
        filename = f"{_safe_filename(base_name)}_{_safe_filename(name)}.csv"
        path = _unique_path(output_dir, filename, used)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        results.append({"filePath": path, "format": "csv", "sheetName": str(name)})
    return results
