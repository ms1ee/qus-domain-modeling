"""数据拆分与导出模块：按字段拆分、合法工作表名检查、Excel/CSV 导出。"""

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rules  # noqa: F401

MAX_SHEET_NAME_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_ILLEGAL_FILE_CHARS = re.compile(r'[<>"|?*:/\\\[\]]')


@dataclass
class ExportFile:
    file_path: str
    format: str
    worksheet_name: str


def is_legal_sheet_name(name):
    """检查字符串是否可作为 Excel 工作表名。"""
    if not isinstance(name, str):
        return False
    if not name.strip() or len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _ILLEGAL_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(value, used=()):
    """将字段值转换为合法且唯一的工作表名。合法名称保持不变。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    used_lower = {u.lower() for u in used}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def split_by_field(df, field):
    """按分类字段的取值拆分数据集，返回 {取值: DataFrame}。空值归入 "空值" 组。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在: {field}")
    keys = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    groups = {}
    for key in keys.unique():
        groups[key] = df.loc[keys == key].reset_index(drop=True)
    return groups


def _named_groups(groups):
    used = []
    named = []
    for key, frame in groups.items():
        name = sanitize_sheet_name(key, used)
        used.append(name)
        named.append((name, frame))
    return named


def _safe_filename(name):
    cleaned = _ILLEGAL_FILE_CHARS.sub("_", name).strip()
    return cleaned or "Sheet"


def export_split_excel(groups, output_dir, rules: Optional[Sequence[FormattingRule]] = None):
    """将每个分组导出为独立的 Excel 文件，工作表名使用合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    results: List[ExportFile] = []
    for name, frame in _named_groups(groups):
        data = apply_formatting_rules(frame, list(rules)) if rules else frame
        path = os.path.abspath(os.path.join(output_dir, _safe_filename(name) + ".xlsx"))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=name, index=False)
        results.append(ExportFile(file_path=path, format="xlsx", worksheet_name=name))
    return results


def export_csv_batch(groups, output_dir, delimiter=",", encoding="utf-8-sig",
                     rules: Optional[Sequence[FormattingRule]] = None):
    """将每个分组批量导出为 CSV 文件。"""
    os.makedirs(output_dir, exist_ok=True)
    results: List[ExportFile] = []
    for name, frame in _named_groups(groups):
        data = apply_formatting_rules(frame, list(rules)) if rules else frame
        path = os.path.abspath(os.path.join(output_dir, _safe_filename(name) + ".csv"))
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        results.append(ExportFile(file_path=path, format="csv", worksheet_name=name))
    return results
