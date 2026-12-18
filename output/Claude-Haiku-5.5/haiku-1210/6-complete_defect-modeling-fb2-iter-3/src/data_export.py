"""数据拆分与导出模块。

按分类字段拆分数据集，使用合法的字段取值作为工作表名称，
每个分组输出为独立的 Excel 文件；可选应用格式化规则。
"""
import os
import re
from typing import Dict, Iterable, List, Optional

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rule

SHEET_NAME_MAX_LENGTH = 31
EMPTY_GROUP_LABEL = "空值"
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _value_to_text(value) -> str:
    if pd.isna(value):
        return EMPTY_GROUP_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return text if text else EMPTY_GROUP_LABEL


def _unique_name(base: str, taken: Iterable[str], max_length: int) -> str:
    taken_lower = {n.lower() for n in taken}
    candidate = base[:max_length]
    counter = 1
    while candidate.lower() in taken_lower:
        suffix = f"_{counter}"
        candidate = base[:max_length - len(suffix)] + suffix
        counter += 1
    return candidate


def sanitize_sheet_name(name, used_names: Iterable[str] = ()) -> str:
    """将字段取值转换为合法的 Excel 工作表名称。

    去除非法字符（[ ] : * ? / \\）、去除首尾撇号、限制 31 个字符、
    并保证在已使用名称中唯一。
    """
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:SHEET_NAME_MAX_LENGTH]
    return _unique_name(text, used_names, SHEET_NAME_MAX_LENGTH)


def sanitize_file_name(name) -> str:
    """将字段取值转换为合法的文件名（不含扩展名）。"""
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return text[:100] if text else "未命名"


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {取值文本: 子数据集}，保持原始出现顺序。"""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    keys = df[field].map(_value_to_text)
    groups: Dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def export_to_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1",
                    formatting_rule: Optional[FormattingRule] = None) -> str:
    """将数据导出为 Excel 文件，返回绝对路径。"""
    data = apply_formatting_rule(df, formatting_rule) if formatting_rule is not None else df
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    safe_sheet = sanitize_sheet_name(sheet_name)
    with pd.ExcelWriter(abs_path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=safe_sheet, index=False)
    return abs_path


def export_split_files(df: pd.DataFrame, field: str, output_dir: str,
                       formatting_rule: Optional[FormattingRule] = None) -> List[str]:
    """按分类字段拆分并为每个取值输出独立的 Excel 文件，返回文件路径列表。"""
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    paths: List[str] = []
    used_files: List[str] = []
    for key, group_df in groups.items():
        file_base = sanitize_file_name(key)
        file_name = _unique_name(file_base, used_files, 200) + ".xlsx"
        used_files.append(file_name[:-5])
        path = os.path.join(output_dir, file_name)
        paths.append(export_to_excel(group_df, path, sheet_name=key,
                                     formatting_rule=formatting_rule))
    return paths
