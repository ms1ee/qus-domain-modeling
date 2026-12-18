"""Rule-based splitting and Excel/CSV export."""

import os
import re
from datetime import datetime

import pandas as pd

from src import data_processor

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\s]')


def legal_sheet_name(name, used_names):
    """Return a legal, unique Excel worksheet name derived from `name`.

    `used_names` is a set that is updated with the returned name.
    """
    base = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    base = base[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    lowered = {item.lower() for item in used_names}
    candidate = base
    index = 2
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate)
    return candidate


def _safe_file_name(name):
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip("._")
    return cleaned[:100] or "table"


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def split_by_field(df, field):
    """Split the dataset by the values of a categorical field.

    Returns dict: legal worksheet name -> DataFrame subset (index reset).
    """
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    keys = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    parts = {}
    used = set()
    for value, group in df.groupby(keys, sort=False):
        name = legal_sheet_name(value, used)
        parts[name] = group.reset_index(drop=True)
    return parts


def export_tables(tables, output_path, output_format="xlsx", format_rules=None,
                  csv_delimiter=",", csv_encoding="utf-8-sig"):
    """Export tables.

    xlsx: one workbook at output_path, one worksheet per table.
    csv:  output_path is a directory; one CSV file per table.
    Returns list of written file paths.
    """
    if not tables:
        raise ValueError("没有可导出的数据。")
    fmt = str(output_format).lower()

    def prepare(df):
        return data_processor.apply_formatting_rule(df, format_rules) if format_rules else df

    if fmt == "xlsx":
        if not output_path.lower().endswith(".xlsx"):
            output_path += ".xlsx"
        _ensure_parent(output_path)
        used = set()
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for name, df in tables.items():
                sheet = legal_sheet_name(name, used)
                prepare(df).to_excel(writer, sheet_name=sheet, index=False)
        return [output_path]

    if fmt == "csv":
        os.makedirs(output_path, exist_ok=True)
        paths = []
        used_files = set()
        for name, df in tables.items():
            base = _safe_file_name(name)
            candidate = base
            index = 2
            while candidate.lower() in {item.lower() for item in used_files}:
                candidate = f"{base}_{index}"
                index += 1
            used_files.add(candidate)
            path = os.path.join(output_path, candidate + ".csv")
            prepare(df).to_csv(path, index=False, sep=csv_delimiter, encoding=csv_encoding)
            paths.append(path)
        return paths

    raise ValueError("导出格式仅支持 xlsx 或 csv。")


def save_single(df, path, output_format="xlsx", format_rules=None, sheet_name="数据"):
    """Save one DataFrame to a single .xlsx or .csv file. Returns the file path."""
    fmt = str(output_format).lower()
    if fmt == "xlsx":
        return export_tables({sheet_name: df}, path, "xlsx", format_rules)[0]
    if fmt == "csv":
        prepared = data_processor.apply_formatting_rule(df, format_rules) if format_rules else df
        if not path.lower().endswith(".csv"):
            path += ".csv"
        _ensure_parent(path)
        prepared.to_csv(path, index=False, encoding="utf-8-sig")
        return path
    raise ValueError("保存格式仅支持 xlsx 或 csv。")


def default_output_path(name, extension, directory="output"):
    """Build a timestamped default output file path."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(directory, f"{_safe_file_name(name)}_{stamp}.{extension}")
