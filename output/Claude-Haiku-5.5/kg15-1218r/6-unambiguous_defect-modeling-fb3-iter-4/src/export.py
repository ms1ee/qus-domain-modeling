"""Data splitting and batch export (Excel and CSV)."""
import os
import re

import pandas as pd

from data_processor import apply_formatting_rules
from models import FormattingRule, OutputFile

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(name, existing=()) -> str:
    """Make a legal, unique Excel worksheet name from a field value."""
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    if base.lower() == "history":
        base = "History_"
    base = base[:MAX_SHEET_NAME_LENGTH]
    taken = {str(e).lower() for e in existing}
    candidate = base
    idx = 2
    while candidate.lower() in taken:
        suffix = f"_{idx}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_filename(name) -> str:
    """Make a legal file name from a field value."""
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return cleaned[:100] or "未命名"


def split_by_field(df: pd.DataFrame, field: str) -> dict:
    """Split the dataset by the values of a field: {value_text: DataFrame}."""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    groups = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def _unique_path(directory: str, base: str, ext: str) -> str:
    path = os.path.join(directory, f"{base}{ext}")
    idx = 2
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{idx}{ext}")
        idx += 1
    return path


def export_split_excel(df: pd.DataFrame, field: str, output_dir: str,
                       rule: FormattingRule | None = None) -> list:
    """Split by field value; each value becomes an independent Excel file whose
    worksheet is named after the (legalised) value."""
    os.makedirs(output_dir, exist_ok=True)
    outputs = []
    for value, part in split_by_field(df, field).items():
        if rule is not None:
            part = apply_formatting_rules(part, rule)
        sheet = sanitize_sheet_name(value)
        path = _unique_path(output_dir, sanitize_filename(value), ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet, index=False)
        outputs.append(OutputFile(file_path=os.path.abspath(path), format="xlsx", sheet_name=sheet))
    return outputs


def export_split_csv(df: pd.DataFrame, field: str, output_dir: str,
                     rule: FormattingRule | None = None, delimiter: str = ",",
                     encoding: str = "utf-8-sig") -> list:
    """Split by field value and export every part as a CSV file."""
    os.makedirs(output_dir, exist_ok=True)
    outputs = []
    for value, part in split_by_field(df, field).items():
        if rule is not None:
            part = apply_formatting_rules(part, rule)
        path = _unique_path(output_dir, sanitize_filename(value), ".csv")
        part.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        outputs.append(OutputFile(file_path=os.path.abspath(path), format="csv", sheet_name=""))
    return outputs
