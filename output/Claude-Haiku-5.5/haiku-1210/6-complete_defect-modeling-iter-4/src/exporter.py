"""Rule-based dataset splitting and Excel export with legal worksheet names."""
import os
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from src.formatting import FormattingConfig, apply_format_config

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def is_legal_sheet_name(name: Any) -> bool:
    """Excel sheet names: 1-31 characters, no []:*?/\\, not starting or ending with an apostrophe."""
    if not isinstance(name, str):
        return False
    if not name.strip() or len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_legal_sheet_name(value: Any) -> str:
    """Convert an arbitrary field value into a legal Excel sheet name."""
    text = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_NAME_LENGTH]


def _safe_file_part(text: Any) -> str:
    return _INVALID_FILE_CHARS.sub("_", str(text)).strip("_")


def _unique_stem(stem: str, used: set) -> str:
    candidate = stem
    index = 2
    while candidate.lower() in used:
        candidate = f"{stem}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df: pd.DataFrame, field: Any) -> Dict[str, pd.DataFrame]:
    """Split df by the distinct non-null values of field."""
    if field not in df.columns:
        raise KeyError(f"字段不存在: {field}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, part in df.groupby(field, sort=False, dropna=True):
        groups[str(value)] = part.copy()
    return groups


def export_dataframe(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """Write df to an .xlsx file with a single worksheet and return the path."""
    if not is_legal_sheet_name(sheet_name):
        raise ValueError(f"工作表名不合法: {sheet_name}")
    if os.path.splitext(path)[1].lower() != ".xlsx":
        path = os.path.splitext(path)[0] + ".xlsx"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split(df: pd.DataFrame, field: Any, output_dir: str, base_name: str = "split",
                 apply_format: bool = False, config: Optional[FormattingConfig] = None) -> List[Dict]:
    """Split by field and write one independent Excel file per value.

    Each file contains one worksheet named after the (legalized) field value.
    Returns a list of dicts with keys filePath, sheetName, originalValue, formattingApplied.
    """
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法导出")
    os.makedirs(output_dir, exist_ok=True)
    rules = config if config is not None else FormattingConfig()
    stem_base = _safe_file_part(base_name) or "split"
    used_stems: set = set()
    records: List[Dict] = []
    for raw_value, part in groups.items():
        sheet = make_legal_sheet_name(raw_value)
        out_df = apply_format_config(part, rules) if apply_format else part
        stem = _unique_stem(f"{stem_base}_{_safe_file_part(sheet) or 'Sheet'}", used_stems)
        path = os.path.join(output_dir, stem + ".xlsx")
        export_dataframe(out_df, path, sheet)
        records.append({
            "filePath": path,
            "sheetName": sheet,
            "originalValue": raw_value,
            "formattingApplied": bool(apply_format),
        })
    return records
