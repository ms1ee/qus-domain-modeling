"""Dataset splitting by categorical field and export to Excel / CSV."""

import codecs
import os
import re
from typing import Dict, List, Optional

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rules

EXPORT_DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t", "space": " "}
EMPTY_GROUP_LABEL = "空值"
INVALID_NAME_CHARS = re.compile(r'[\[\]:*?/\\<>|"]')


def _group_key(value) -> str:
    if pd.isna(value):
        return EMPTY_GROUP_LABEL
    text = str(value).strip()
    return text if text else EMPTY_GROUP_LABEL


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """Split the dataset by the values of a categorical field."""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].map(_group_key)
    groups: Dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[str(key)] = df[keys == key].reset_index(drop=True)
    return groups


def make_safe_name(name: str, used: set, max_length: int = 31) -> str:
    """Turn a value into a legal worksheet/file name, unique within 'used'."""
    cleaned = INVALID_NAME_CHARS.sub("_", str(name)).strip().strip("'")
    cleaned = (cleaned or "Sheet")[:max_length]
    candidate = cleaned
    counter = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{counter}"
        candidate = cleaned[:max_length - len(suffix)] + suffix
        counter += 1
    used.add(candidate)
    return candidate


def _ensure_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_split_excel(parts: Dict[str, pd.DataFrame], output_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[str]:
    """Write each group to an independent Excel file; the worksheet is named by the legal value."""
    os.makedirs(output_dir, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for key, part in parts.items():
        stem = make_safe_name(key, used_files, max_length=100)
        out_df = apply_formatting_rules(part, rule) if rule is not None else part
        sheet_name = make_safe_name(key, set(), max_length=31)
        path = os.path.join(output_dir, f"{stem}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def export_split_csv(parts: Dict[str, pd.DataFrame], output_dir: str, delimiter: str,
                     encoding: str, rule: Optional[FormattingRule] = None) -> List[str]:
    """Batch export each group to a CSV file with the given delimiter and encoding."""
    if delimiter not in EXPORT_DELIMITERS:
        raise ValueError("分隔符类型无效。")
    _ensure_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for key, part in parts.items():
        stem = make_safe_name(key, used_files, max_length=100)
        out_df = apply_formatting_rules(part, rule) if rule is not None else part
        path = os.path.join(output_dir, f"{stem}.csv")
        out_df.to_csv(path, sep=EXPORT_DELIMITERS[delimiter], index=False, encoding=encoding)
        paths.append(path)
    return paths
