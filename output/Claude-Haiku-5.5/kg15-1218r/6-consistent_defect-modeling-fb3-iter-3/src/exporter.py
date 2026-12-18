"""Data splitting by field values and export to Excel / CSV."""

import codecs
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import pandas as pd

import data_processor as dp

MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_STEM_LENGTH = 100
EMPTY_GROUP_LABEL = "空值"
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\x00-\x1f]')


@dataclass
class ExportFile:
    filePath: str
    format: str
    sheetName: str = ""


def is_legal_sheet_name(name: str) -> bool:
    if not isinstance(name, str) or not (1 <= len(name) <= MAX_SHEET_NAME_LENGTH):
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(value, used: Set[str]) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    index = 1
    lowered = {n.lower() for n in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_file_stem(value) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(value)).strip()
    return (text or "unnamed")[:MAX_FILE_STEM_LENGTH]


def _unique_file_name(stem: str, ext: str, used: Set[str]) -> str:
    name = f"{stem}{ext}"
    index = 1
    while name.lower() in used:
        name = f"{stem}_{index}{ext}"
        index += 1
    used.add(name.lower())
    return name


def split_by_field(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    if field_name not in df.columns:
        raise ValueError(f"拆分字段不存在: {field_name}")
    labels = df[field_name].astype(object).where(df[field_name].notna(), EMPTY_GROUP_LABEL).astype(str)
    groups: Dict[str, pd.DataFrame] = {}
    for label in pd.unique(labels):
        groups[label] = df[labels == label].reset_index(drop=True)
    return groups


def export_split_excel(df: pd.DataFrame, field_name: str, output_dir: str, base_name: str,
                       rules: Optional[dp.FormatRules] = None) -> List[ExportFile]:
    """One independent Excel file per distinct field value; the worksheet is named after the value."""
    groups = split_by_field(df, field_name)
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    results: List[ExportFile] = []
    for label, sub in groups.items():
        if rules is not None and not rules.is_empty():
            sub = dp.apply_format_rules(sub, rules)
        sheet = sanitize_sheet_name(label, set())
        file_name = _unique_file_name(f"{sanitize_file_stem(base_name)}_{sanitize_file_stem(label)}",
                                      ".xlsx", used_files)
        path = os.path.abspath(os.path.join(output_dir, file_name))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        results.append(ExportFile(path, "xlsx", sheet))
    return results


def export_formatted_excel(df: pd.DataFrame, path: str,
                           rules: Optional[dp.FormatRules] = None) -> ExportFile:
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    out = df
    if rules is not None and not rules.is_empty():
        out = dp.apply_format_rules(df, rules)
    sheet = sanitize_sheet_name(os.path.splitext(os.path.basename(abs_path))[0], set())
    out.to_excel(abs_path, sheet_name=sheet, index=False, engine="openpyxl")
    return ExportFile(abs_path, "xlsx", sheet)


def export_csv_batch(df: pd.DataFrame, output_dir: str, base_name: str, delimiter: str,
                     encoding: str, split_field: Optional[str] = None,
                     rules: Optional[dp.FormatRules] = None) -> List[ExportFile]:
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码: {encoding}")
    os.makedirs(output_dir, exist_ok=True)
    if split_field:
        groups = split_by_field(df, split_field)
    else:
        groups = {"全部数据": df.reset_index(drop=True)}
    used: Set[str] = set()
    results: List[ExportFile] = []
    for label, sub in groups.items():
        if rules is not None and not rules.is_empty():
            sub = dp.apply_format_rules(sub, rules)
        stem = sanitize_file_stem(base_name)
        if split_field:
            stem = f"{stem}_{sanitize_file_stem(label)}"
        file_name = _unique_file_name(stem, ".csv", used)
        path = os.path.abspath(os.path.join(output_dir, file_name))
        sub.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        results.append(ExportFile(path, "csv", ""))
    return results
