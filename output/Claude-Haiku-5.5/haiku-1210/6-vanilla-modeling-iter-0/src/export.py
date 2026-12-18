"""Split datasets by field values and export to Excel or CSV."""

import codecs
import os
import re
from typing import Dict, List

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
MAX_SHEET_NAME_LENGTH = 31
EMPTY_GROUP_LABEL = "空值"


def is_legal_sheet_name(name: str) -> bool:
    return (
        bool(name)
        and len(name) <= MAX_SHEET_NAME_LENGTH
        and INVALID_SHEET_CHARS.search(name) is None
        and not name.startswith("'")
        and not name.endswith("'")
    )


def sanitize_sheet_name(value, used: set) -> str:
    """Convert a field value into a legal, unique Excel worksheet name."""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    lowered_used = {item.lower() for item in used}
    while candidate.lower() in lowered_used:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_file_name(value, used: set) -> str:
    name = INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    if not name:
        name = "file"
    candidate = name
    index = 1
    lowered_used = {item.lower() for item in used}
    while candidate.lower() in lowered_used:
        candidate = f"{name}_{index}"
        index += 1
    used.add(candidate)
    return candidate


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split a dataset by distinct values of `field`. Missing values form a separate group."""
    if field not in df.columns:
        raise ValueError(f"拆分字段 '{field}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(field, sort=False, dropna=False):
        key = EMPTY_GROUP_LABEL if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], group])
        else:
            groups[key] = group.copy()
    if not groups:
        raise ValueError("拆分字段没有任何取值。")
    return groups


def export_split_workbook(groups: Dict[str, pd.DataFrame], path: str) -> Dict[str, str]:
    """Write all groups into one Excel workbook, one worksheet per group.

    Returns a mapping: original group value -> worksheet name actually used.
    """
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    used: set = set()
    name_map: Dict[str, str] = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, df in groups.items():
            sheet = sanitize_sheet_name(key, used)
            name_map[key] = sheet
            df.to_excel(writer, sheet_name=sheet, index=False)
    return name_map


def export_split_excel_files(groups: Dict[str, pd.DataFrame], out_dir: str) -> List[str]:
    """Write each group into an independent Excel file."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(out_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, df in groups.items():
        stem = sanitize_file_name(key, used)
        path = os.path.join(out_dir, f"{stem}.xlsx")
        df.to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def export_csv_batch(groups: Dict[str, pd.DataFrame], out_dir: str, delimiter: str,
                     encoding: str) -> List[str]:
    """Batch export each group to a CSV file with the given delimiter and encoding."""
    if not groups:
        raise ValueError("没有可导出的数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, df in groups.items():
        stem = sanitize_file_name(key, used)
        path = os.path.join(out_dir, f"{stem}.csv")
        df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
