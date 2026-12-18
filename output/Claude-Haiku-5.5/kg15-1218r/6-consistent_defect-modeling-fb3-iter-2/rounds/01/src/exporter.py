"""Dataset splitting and export (Excel and CSV)."""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd

from src.data_processor import apply_formatting_rule
from src.models import FormattingRule

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]')


def is_legal_sheet_name(name: str) -> bool:
    """Check whether a value can be used directly as an Excel worksheet name."""
    if not name or len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_sheet_name(value, used: Set[str]) -> Tuple[str, bool]:
    """Turn a value into a unique legal worksheet name. Returns (name, was_changed)."""
    text = "" if pd.isna(value) else str(value)
    name = INVALID_SHEET_CHARS.sub("_", text).strip("'")[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    unique = name
    index = 2
    while unique.lower() in used:
        suffix = f"_{index}"
        unique = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(unique.lower())
    return unique, unique != text


def _safe_file_name(name: str) -> str:
    cleaned = INVALID_FILE_CHARS.sub("_", name).strip("._") or "export"
    return cleaned[:120]


def _key_text(value) -> str:
    return "空值" if pd.isna(value) else str(value)


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split a dataset into subsets by the values of a field."""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    subsets: Dict[str, pd.DataFrame] = {}
    for key, group in df.groupby(field, sort=False, dropna=False):
        subsets[_key_text(key)] = group.reset_index(drop=True)
    return subsets


def _prepare(df: pd.DataFrame, rule: Optional[FormattingRule]) -> pd.DataFrame:
    return apply_formatting_rule(df, rule) if rule is not None else df


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1",
                 rule: Optional[FormattingRule] = None) -> str:
    """Export a DataFrame to an Excel file (optionally applying formatting rules)."""
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    sheet, _ = make_sheet_name(sheet_name, set())
    data = _prepare(df, rule)
    with pd.ExcelWriter(abs_path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet, index=False)
    return abs_path


def export_split_excel(subsets: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       rule: Optional[FormattingRule] = None) -> List[dict]:
    """Write each subset to an independent Excel file; the worksheet is named by the field value.

    Returns a list of dicts: {"path", "sheet", "renamed"}.
    """
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for key, subset in subsets.items():
        sheet, renamed = make_sheet_name(key, set())
        file_name = _safe_file_name(f"{base_name}_{key}") + ".xlsx"
        path = os.path.abspath(os.path.join(output_dir, file_name))
        data = _prepare(subset, rule)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"path": path, "sheet": sheet, "renamed": renamed})
    return results


def export_csv(frames: Dict[str, pd.DataFrame], output_dir: str, delimiter: str,
               encoding: str, rule: Optional[FormattingRule] = None,
               base_name: Optional[str] = None) -> List[str]:
    """Batch export DataFrames to CSV files with the given delimiter and encoding."""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, df in frames.items():
        label = f"{base_name}_{key}" if base_name else key
        path = os.path.abspath(os.path.join(output_dir, _safe_file_name(label) + ".csv"))
        data = _prepare(df, rule)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
