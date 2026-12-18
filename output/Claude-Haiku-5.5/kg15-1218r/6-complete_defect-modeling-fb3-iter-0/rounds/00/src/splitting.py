"""Data splitting and export module."""
import os
import re

import pandas as pd

from fileutils import safe_stem, unique_path
from formatting import apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31
EMPTY_KEY_LABEL = "空值"


def value_label(value):
    """Text label of a field value; missing values get a placeholder label."""
    if pd.isna(value):
        return EMPTY_KEY_LABEL
    return str(value)


def sanitize_sheet_name(value, used_names=None):
    """Make a legal, unique Excel worksheet name from a field value."""
    name = INVALID_SHEET_CHARS.sub("_", value_label(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    used = used_names if used_names is not None else set()
    lowered = {existing.lower() for existing in used}
    candidate = name
    index = 1
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def split_by_field(df, field):
    """Split the DataFrame by the values of a categorical field: label -> sub-DataFrame."""
    if field not in df.columns:
        raise KeyError(f"字段不存在: {field}")
    groups = {}
    for key, subset in df.groupby(field, sort=False, dropna=False):
        groups[value_label(key)] = subset.reset_index(drop=True)
    return groups


def export_split(df, field, output_dir, base_name, formatting_rule=None):
    """Export one independent Excel file per field value; returns the list of file paths.

    The worksheet inside each file is named after the (sanitized) field value.
    """
    if df is None or df.empty:
        raise ValueError("数据为空，无法拆分导出")
    groups = split_by_field(df, field)
    os.makedirs(output_dir, exist_ok=True)
    reserved_paths = set()
    paths = []
    for label, subset in groups.items():
        data = apply_formatting_rule(subset, formatting_rule) if formatting_rule else subset
        sheet_name = sanitize_sheet_name(label, set())
        stem = safe_stem(base_name) + "_" + safe_stem(label)
        path = unique_path(output_dir, stem or "拆分结果", ".xlsx", reserved_paths)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths
