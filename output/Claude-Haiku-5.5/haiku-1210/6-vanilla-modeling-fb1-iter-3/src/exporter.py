"""数据拆分与导出：按字段拆分、工作表名合法性检查、Excel/CSV 导出。"""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from src.formatter import apply_formatting_rule
from src.models import FormattingRule

ILLEGAL_SHEET_CHARS = r"[\[\]:*?/\\]"
MAX_SHEET_NAME_LENGTH = 31
MISSING_GROUP_NAME = "空值"


def check_sheet_name(name: str) -> Tuple[bool, str]:
    """检查名称能否作为 Excel 工作表名，返回 (是否合法, 说明)。"""
    if not name or not name.strip():
        return False, "名称为空"
    if re.search(ILLEGAL_SHEET_CHARS, name):
        return False, "包含非法字符 [ ] : * ? / \\"
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False, f"超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    return True, "合法"


def make_legal_sheet_name(name: str, used: set) -> Tuple[str, bool]:
    """将任意字段值转换为合法且唯一的工作表名，返回 (名称, 是否发生改写)。"""
    cleaned = re.sub(ILLEGAL_SHEET_CHARS, "_", name).strip() or "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    candidate = cleaned
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = cleaned[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate, candidate != name


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据集，键为取值的文本形式。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, sub in df.groupby(field, sort=False, dropna=False):
        name = MISSING_GROUP_NAME if pd.isna(value) else str(value)
        piece = sub.reset_index(drop=True)
        if name in groups:
            groups[name] = pd.concat([groups[name], piece], ignore_index=True)
        else:
            groups[name] = piece
    if not groups:
        raise ValueError("字段没有可拆分的取值。")
    return groups


def _safe_file_base(name: str) -> str:
    base = re.sub(r'[\\/:*?"<>|\[\]]', "_", name).strip() or "Sheet"
    return base[:100]


def _unique_file_path(directory: str, base: str, ext: str, used: set) -> str:
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return os.path.join(directory, f"{candidate}{ext}")


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def normalize_delimiter(delimiter: str) -> str:
    if delimiter is None or delimiter == "":
        raise ValueError("CSV 分隔符不能为空。")
    if delimiter in ("\\t", "tab", "TAB"):
        return "\t"
    if len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符（或 \\t 表示制表符）。")
    return delimiter


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[dict]:
    """每个拆分分组输出一个独立 Excel 文件，工作表名使用合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    results: List[dict] = []
    used_files: set = set()
    for name, data in groups.items():
        sheet_name, renamed = make_legal_sheet_name(name, set())
        file_path = _unique_file_path(output_dir, _safe_file_base(name), ".xlsx", used_files)
        out_df = apply_formatting_rule(data, rule) if rule is not None else data
        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet_name, index=False)
        results.append({
            "filePath": os.path.abspath(file_path),
            "format": "xlsx",
            "sheetName": sheet_name,
            "originalName": name,
            "renamed": renamed,
        })
    return results


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig",
                     rule: Optional[FormattingRule] = None) -> List[dict]:
    """每个拆分分组输出一个 CSV 文件，支持指定分隔符与编码。"""
    sep = normalize_delimiter(delimiter)
    enc = validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    results: List[dict] = []
    used_files: set = set()
    for name, data in groups.items():
        file_path = _unique_file_path(output_dir, _safe_file_base(name), ".csv", used_files)
        out_df = apply_formatting_rule(data, rule) if rule is not None else data
        out_df.to_csv(file_path, sep=sep, index=False, encoding=enc)
        results.append({
            "filePath": os.path.abspath(file_path),
            "format": "csv",
            "sheetName": "",
            "originalName": name,
            "renamed": False,
        })
    return results
