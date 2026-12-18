"""Rule-based dataset splitting and export to independent Excel files."""
import os
import re

import pandas as pd

from data_processor import apply_formatting_rule
from models import ExportFile

EMPTY_LABEL = "空值"
MAX_SHEET_NAME_LENGTH = 31
_INVALID_NAME_CHARS = re.compile(r'[\\/*?:\[\]<>|"]')


def group_label(value):
    """Convert a category value into a text label."""
    if pd.isna(value):
        return EMPTY_LABEL
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return text if text else EMPTY_LABEL


def sanitize_name(text, used, max_length=MAX_SHEET_NAME_LENGTH):
    """Produce a legal Excel sheet/file name that is unique within `used` (case-insensitive).

    Illegal characters are replaced, length is limited to 31, and a numeric suffix is
    appended when the name already exists. The chosen name is added to `used`.
    """
    name = _INVALID_NAME_CHARS.sub("_", str(text)).strip().strip("'").strip()
    if not name:
        name = "工作表"
    if name.lower() == "history":
        name = f"{name}_"
    name = name[:max_length]
    candidate = name
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = name[:max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df, field):
    """Split the dataset by the values of a categorical field.

    Returns an ordered dict {label: DataFrame}.
    """
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups = {}
    for value, subset in df.groupby(field, sort=False, dropna=False):
        label = group_label(value)
        if label in groups:
            groups[label] = pd.concat([groups[label], subset])
        else:
            groups[label] = subset.copy()
    return groups


def export_split_files(df, field, output_dir, rule=None):
    """Export each group as an independent Excel file.

    The sheet name and the file name are derived from the category value after
    legality checks. If rule is given, the formatting rule is applied before export.
    Returns a list of ExportFile records.
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field)
    used_sheets = set()
    used_files = set()
    exports = []
    for label, subset in groups.items():
        sheet_name = sanitize_name(label, used_sheets)
        file_base = sanitize_name(label, used_files)
        file_path = os.path.join(output_dir, f"{file_base}.xlsx")
        data = subset.reset_index(drop=True)
        if rule is not None:
            data = apply_formatting_rule(data, rule)
        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        exports.append(ExportFile(os.path.basename(file_path), sheet_name, rule is not None))
    return exports
