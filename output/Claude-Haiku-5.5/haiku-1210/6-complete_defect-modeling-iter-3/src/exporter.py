"""Dataset splitting by field values and Excel export."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd

from src import data_processor

ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class ExportOutput:
    file_path: str
    sheet_name: str
    formatting_applied: bool


def make_legal_sheet_name(value: object, used: Set[str]) -> str:
    """Convert a value into a legal, unique Excel worksheet name."""
    text = "空值" if pd.isna(value) else str(value)
    name = ILLEGAL_SHEET_CHARS.sub("_", text).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
        lowered = {item.lower() for item in used}
    used.add(candidate)
    return candidate


def make_legal_file_name(text: str) -> str:
    cleaned = ILLEGAL_FILE_CHARS.sub("_", text).strip("._")
    return cleaned or "output"


def split_dataframe(df: pd.DataFrame, field: str) -> Dict[str, Tuple[object, pd.DataFrame]]:
    """Split data by the values of `field`. Returns {legal_sheet_name: (value, subset)}."""
    if field not in df.columns:
        raise ValueError(f"拆分字段 '{field}' 不存在。")
    used: Set[str] = set()
    result: Dict[str, Tuple[object, pd.DataFrame]] = {}
    for value, group in df.groupby(field, sort=False, dropna=False):
        sheet = make_legal_sheet_name(value, used)
        result[sheet] = (value, group.reset_index(drop=True))
    return result


def export_split(
    df: pd.DataFrame,
    field: str,
    output_dir: str,
    base_name: str,
    rule: Optional[data_processor.FormattingRule] = None,
) -> List[ExportOutput]:
    """Write one independent Excel file per field value; the sheet is named by the value."""
    os.makedirs(output_dir, exist_ok=True)
    outputs: List[ExportOutput] = []
    for sheet, (_, subset) in split_dataframe(df, field).items():
        data = subset
        applied = False
        if rule is not None:
            data = data_processor.apply_formatting_rule(subset, rule)
            applied = True
        file_name = (
            f"{make_legal_file_name(base_name)}_{make_legal_file_name(sheet)}.xlsx"
        )
        path = os.path.join(output_dir, file_name)
        data.to_excel(path, sheet_name=sheet, index=False)
        outputs.append(ExportOutput(os.path.abspath(path), sheet, applied))
    return outputs


def export_dataframe(
    df: pd.DataFrame,
    path: str,
    sheet_name: str = "Sheet1",
    rule: Optional[data_processor.FormattingRule] = None,
) -> ExportOutput:
    """Export a DataFrame to an Excel file, optionally applying a formatting rule."""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    sheet = make_legal_sheet_name(sheet_name, set())
    data = df
    applied = False
    if rule is not None:
        data = data_processor.apply_formatting_rule(df, rule)
        applied = True
    data.to_excel(path, sheet_name=sheet, index=False)
    return ExportOutput(os.path.abspath(path), sheet, applied)
