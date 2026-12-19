"""Data splitting by categorical field and export to Excel / CSV."""

import os
import re

import pandas as pd

from data_processor import apply_format_config

MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100
INVALID_NAME_PATTERN = r"[\[\]:*?/\\]"


def is_legal_sheet_name(name):
    """Check whether a value can be used directly as an Excel worksheet name."""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if re.search(INVALID_NAME_PATTERN, name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_name(value, default="Sheet", max_length=MAX_SHEET_NAME_LENGTH):
    """Convert a field value into a legal worksheet / file name."""
    text = "" if value is None else str(value)
    text = re.sub(INVALID_NAME_PATTERN, "_", text).strip().strip("'").strip()
    text = text[:max_length].strip()
    return text or default


def _make_unique(name, used, max_length):
    candidate = name
    counter = 2
    while candidate.lower() in used:
        suffix = f"_{counter}"
        candidate = name[: max_length - len(suffix)] + suffix
        counter += 1
    used.add(candidate.lower())
    return candidate


def build_sheet_names(values):
    """Map each original field value to a unique, legal worksheet name."""
    used = set()
    mapping = {}
    for value in values:
        name = sanitize_name(value, "Sheet", MAX_SHEET_NAME_LENGTH)
        mapping[value] = _make_unique(name, used, MAX_SHEET_NAME_LENGTH)
    return mapping


def split_by_field(df, field):
    """Split the DataFrame by the distinct values of a field (missing values excluded)."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups = {}
    for value, part in df.dropna(subset=[field]).groupby(field, sort=False):
        groups[str(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    return groups


def export_split_to_excel(df, field, output_dir, format_config=None, separate_files=False):
    """Export split groups to Excel.

    separate_files=False: one workbook, one worksheet per field value.
    separate_files=True : one independent Excel file per field value.
    Returns (list of written paths, mapping original value -> worksheet name).
    """
    groups = split_by_field(df, field)
    if format_config:
        groups = {key: apply_format_config(part, format_config) for key, part in groups.items()}
    os.makedirs(output_dir, exist_ok=True)
    sheet_names = build_sheet_names(list(groups.keys()))
    paths = []

    if separate_files:
        used_files = set()
        for key, part in groups.items():
            base = _make_unique(
                sanitize_name(key, "group", MAX_FILE_NAME_LENGTH), used_files, MAX_FILE_NAME_LENGTH
            )
            path = os.path.join(output_dir, f"{base}.xlsx")
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                part.to_excel(writer, sheet_name=sheet_names[key], index=False)
            paths.append(path)
    else:
        base = sanitize_name(f"split_by_{field}", "split", MAX_FILE_NAME_LENGTH)
        path = os.path.join(output_dir, f"{base}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, part in groups.items():
                part.to_excel(writer, sheet_name=sheet_names[key], index=False)
        paths.append(path)
    return paths, sheet_names


def export_split_to_csv(df, field, output_dir, delimiter=",", encoding="utf-8-sig", format_config=None):
    """Batch export each split group to a CSV file with the given delimiter and encoding."""
    groups = split_by_field(df, field)
    if format_config:
        groups = {key: apply_format_config(part, format_config) for key, part in groups.items()}
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    paths = []
    for key, part in groups.items():
        base = _make_unique(
            sanitize_name(key, "group", MAX_FILE_NAME_LENGTH), used_files, MAX_FILE_NAME_LENGTH
        )
        path = os.path.join(output_dir, f"{base}.csv")
        part.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths
