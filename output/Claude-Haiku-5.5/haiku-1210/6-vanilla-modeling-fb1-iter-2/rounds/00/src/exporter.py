"""Data splitting and export functions (Excel and CSV)."""

import codecs
import os
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.data_processor import FormattingRule, apply_formatting_rule

EMPTY_LABEL = "空值"
SUPPORTED_CSV_DELIMITERS = [",", ";", "\t", "|"]
RESERVED_SHEET_NAMES = {"history"}
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/\?\*\[\]:]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def normalize_value(value) -> str:
    if pd.isna(value):
        return EMPTY_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_dataset(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    keys = df[field_name].map(normalize_value)
    return {key: df[keys == key].copy() for key in keys.unique()}


def build_sheet_names(values) -> Dict[str, str]:
    """Convert category values to legal, unique Excel worksheet names (<=31 chars)."""
    used = set()
    result = {}
    for value in values:
        name = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
        if not name:
            name = EMPTY_LABEL
        name = name[:31]
        if name.lower() in RESERVED_SHEET_NAMES:
            name = name + "_"
        base = name
        counter = 2
        while name.lower() in used:
            suffix = f"_{counter}"
            name = base[:31 - len(suffix)] + suffix
            counter += 1
        used.add(name.lower())
        result[value] = name
    return result


def safe_filename(value, max_length: int = 80) -> str:
    name = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return name[:max_length] or EMPTY_LABEL


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    counter = 1
    while os.path.exists(f"{base}_{counter}{ext}"):
        counter += 1
    return f"{base}_{counter}{ext}"


def validate_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def validate_delimiter(delimiter: str) -> None:
    if delimiter not in SUPPORTED_CSV_DELIMITERS:
        raise ValueError("分隔符仅支持逗号、分号、制表符或竖线。")


def export_split_excel(df: pd.DataFrame, field_name: str, output_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[Tuple[str, str]]:
    """Split by category; each category becomes an independent Excel file.

    Returns a list of (file path, worksheet name).
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_dataset(df, field_name)
    names = build_sheet_names(groups.keys())
    results = []
    for value, sub in groups.items():
        out = apply_formatting_rule(sub, rule) if rule else sub
        path = unique_path(os.path.join(output_dir, safe_filename(value) + ".xlsx"))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out.to_excel(writer, sheet_name=names[value], index=False)
        results.append((path, names[value]))
    return results


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
               encoding: str = "utf-8-sig", rule: Optional[FormattingRule] = None) -> str:
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    out = apply_formatting_rule(df, rule) if rule else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    out.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path


def export_split_csv(df: pd.DataFrame, field_name: str, output_dir: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig",
                     rule: Optional[FormattingRule] = None) -> List[str]:
    os.makedirs(output_dir, exist_ok=True)
    groups = split_dataset(df, field_name)
    paths = []
    for value, sub in groups.items():
        path = unique_path(os.path.join(output_dir, safe_filename(value) + ".csv"))
        paths.append(export_csv(sub, path, delimiter, encoding, rule))
    return paths


def export_datasets_csv(datasets: Dict[str, pd.DataFrame], output_dir: str,
                        delimiter: str = ",", encoding: str = "utf-8-sig",
                        rule: Optional[FormattingRule] = None) -> List[str]:
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for name, df in datasets.items():
        path = unique_path(os.path.join(output_dir, safe_filename(name) + ".csv"))
        paths.append(export_csv(df, path, delimiter, encoding, rule))
    return paths
