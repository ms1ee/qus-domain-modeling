"""Dataset splitting by categorical field and Excel / CSV export."""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List

import pandas as pd

ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_LEN = 31
MISSING_LABEL = "缺失值"
CSV_DELIMITERS = (",", ";", "\t", " ")


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    if field not in df.columns:
        raise ValueError(f"字段不存在: {field}")
    keys = df[field].map(lambda v: MISSING_LABEL if pd.isna(v) else str(v))
    groups: Dict[str, pd.DataFrame] = {}
    for key, sub in df.groupby(keys, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def check_sheet_name(value, used: set) -> tuple:
    """Turn a value into a legal Excel sheet name, unique within `used`.
    Returns (sheet_name, changed_flag)."""
    original = str(value)
    name = ILLEGAL_SHEET_CHARS.sub("_", original).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_LEN]
    candidate = name
    index = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[: MAX_SHEET_LEN - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate, candidate != original


def _safe_file_stem(name: str) -> str:
    stem = ILLEGAL_FILE_CHARS.sub("_", name).strip()
    return stem[:100] or "file"


def _unique_path(directory: str, stem: str, ext: str) -> str:
    path = os.path.join(directory, f"{stem}{ext}")
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{index}{ext}")
        index += 1
    return path


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str) -> List[dict]:
    """Write each group to an independent .xlsx file; the worksheet uses the legal group value."""
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for key, sub in groups.items():
        sheet, changed = check_sheet_name(key, set())
        path = _unique_path(output_dir, _safe_file_stem(key), ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"group": key, "file": os.path.abspath(path),
                        "sheet": sheet, "renamed": changed})
    return results


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str,
                     delimiter: str, encoding: str) -> List[str]:
    if delimiter not in CSV_DELIMITERS:
        raise ValueError("CSV 分隔符无效。")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码: {encoding}") from exc
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        path = _unique_path(output_dir, _safe_file_stem(key), ".csv")
        sub.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths
