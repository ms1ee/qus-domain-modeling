"""Rule-based splitting by field value and export to Excel / CSV."""
import os
import re
from dataclasses import dataclass
from typing import List, Optional, Set

import pandas as pd

import formatter

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}
EMPTY_VALUE_LABEL = "空值"
ALLOWED_SEPARATORS = (",", ";", "\t")


@dataclass
class Partition:
    field_value: str
    sheet_name: str
    data: pd.DataFrame

    @property
    def row_count(self) -> int:
        return len(self.data)


def normalize_sheet_name(value, used_names: Set[str]) -> str:
    """将字段值转换为合法且唯一的Excel工作表名（不超过31字符，不含 \\ / ? * [ ] :）。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = EMPTY_VALUE_LABEL
    if name.lower() in RESERVED_SHEET_NAMES:
        name = f"{name}_数据"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 2
    while candidate.lower() in used_names:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate.lower())
    return candidate


def safe_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(text)).strip(" .")
    return cleaned[:80] or "未命名"


def split_by_field(df: pd.DataFrame, field: str) -> List[Partition]:
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    if df.empty:
        raise ValueError("数据为空，无法拆分。")
    used: Set[str] = set()
    partitions: List[Partition] = []
    for value, group in df.groupby(field, sort=False, dropna=False):
        label = EMPTY_VALUE_LABEL if pd.isna(value) else str(value)
        sheet = normalize_sheet_name(label, used)
        partitions.append(Partition(label, sheet, group.reset_index(drop=True)))
    return partitions


def _apply_rule(df: pd.DataFrame, rule: Optional[formatter.FormattingRule]) -> pd.DataFrame:
    if rule is None or rule.is_empty():
        return df.copy()
    return formatter.apply_formatting_rule(df, rule)


def _ensure_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    index = 1
    while True:
        candidate = f"{root}_{index}{ext}"
        if not os.path.exists(candidate):
            return candidate
        index += 1


def export_split_excel(partitions: List[Partition], output_dir: str, base_name: str,
                       rule: Optional[formatter.FormattingRule] = None) -> List[str]:
    """每个分组输出为独立Excel文件，工作表名为合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for part in partitions:
        data = _apply_rule(part.data, rule)
        filename = f"{safe_filename(base_name)}_{safe_filename(part.field_value)}.xlsx"
        path = _unique_path(os.path.join(output_dir, filename))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=part.sheet_name, index=False)
        paths.append(path)
    return paths


def export_split_csv(partitions: List[Partition], output_dir: str, base_name: str,
                     encoding: str = "utf-8-sig", separator: str = ",",
                     rule: Optional[formatter.FormattingRule] = None) -> List[str]:
    if separator not in ALLOWED_SEPARATORS:
        raise ValueError("CSV分隔符仅支持逗号、分号或Tab。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for part in partitions:
        data = _apply_rule(part.data, rule)
        filename = f"{safe_filename(base_name)}_{safe_filename(part.field_value)}.csv"
        path = _unique_path(os.path.join(output_dir, filename))
        data.to_csv(path, index=False, sep=separator, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1",
                           rule: Optional[formatter.FormattingRule] = None) -> str:
    _ensure_dir(path)
    data = _apply_rule(df, rule)
    path = _unique_path(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=normalize_sheet_name(sheet_name, set()), index=False)
    return os.path.abspath(path)


def export_dataframe_csv(df: pd.DataFrame, path: str, encoding: str = "utf-8-sig",
                         separator: str = ",", rule: Optional[formatter.FormattingRule] = None) -> str:
    if separator not in ALLOWED_SEPARATORS:
        raise ValueError("CSV分隔符仅支持逗号、分号或Tab。")
    _ensure_dir(path)
    data = _apply_rule(df, rule)
    path = _unique_path(path)
    data.to_csv(path, index=False, sep=separator, encoding=encoding)
    return os.path.abspath(path)
