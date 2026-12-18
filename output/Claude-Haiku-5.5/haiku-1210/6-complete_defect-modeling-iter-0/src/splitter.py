"""Rule-based dataset splitting and Excel export."""
import os
import re
from typing import Dict, List, Optional

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rule, is_missing, require_columns, to_text
from models import OutputFile

SHEET_NAME_MAX_LENGTH = 31
DEFAULT_SHEET_NAME = "Sheet"
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
FILENAME_MAX_LENGTH = 60


def is_valid_sheet_name(name: str) -> bool:
    """Check whether a string is a legal Excel worksheet name."""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > SHEET_NAME_MAX_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(value: Any, used_names: set) -> str:
    """Convert a field value into a legal and unique worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", to_text(value)).strip().strip("'").strip()
    if not text:
        text = DEFAULT_SHEET_NAME
    text = text[:SHEET_NAME_MAX_LENGTH]
    candidate = text
    index = 1
    lowered = {name.lower() for name in used_names}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate)
    return candidate


def safe_filename(text: str) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(text)).strip()
    cleaned = cleaned[:FILENAME_MAX_LENGTH].strip()
    return cleaned or "未命名"


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the distinct values of a categorical field."""
    require_columns(df, field)
    groups: Dict[str, pd.DataFrame] = {}
    valid = df[df[field].notna()]
    for key, group in valid.groupby(field, sort=False):
        name = to_text(key)
        if not name.strip():
            continue
        if name in groups:
            groups[name] = pd.concat([groups[name], group])
        else:
            groups[name] = group
    return {name: group.reset_index(drop=True) for name, group in groups.items()}


def _unique_path(directory: str, file_name: str, used_paths: set) -> str:
    stem, ext = os.path.splitext(file_name)
    candidate = os.path.join(directory, file_name)
    index = 1
    while candidate in used_paths or os.path.exists(candidate):
        candidate = os.path.join(directory, f"{stem}_{index}{ext}")
        index += 1
    used_paths.add(candidate)
    return candidate


def export_dataframe(df: pd.DataFrame, file_path: str, sheet_name: str = "Sheet1",
                     rule: Optional[FormattingRule] = None) -> OutputFile:
    """Export a single DataFrame to an Excel file, optionally applying a formatting rule."""
    data = apply_formatting_rule(df, rule) if rule is not None else df
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    sheet = sanitize_sheet_name(sheet_name, set())
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet, index=False)
    return OutputFile(file_path=file_path, sheet_name=sheet)


def export_split(df: pd.DataFrame, field: str, output_dir: str, base_name: str,
                 rule: Optional[FormattingRule] = None) -> List[OutputFile]:
    """Split by field and write one independent Excel file per category.
    Each category value is checked and used as the worksheet name."""
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("所选字段没有可用于拆分的有效值。")
    os.makedirs(output_dir, exist_ok=True)
    used_sheets: set = set()
    used_paths: set = set()
    outputs: List[OutputFile] = []
    for category, group in groups.items():
        sheet_name = sanitize_sheet_name(category, used_sheets)
        file_name = f"{safe_filename(base_name)}_{safe_filename(category)}.xlsx"
        path = _unique_path(os.path.abspath(output_dir), file_name, used_paths)
        data = apply_formatting_rule(group, rule) if rule is not None else group
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        outputs.append(OutputFile(file_path=path, sheet_name=sheet_name))
    return outputs
