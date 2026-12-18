"""数据拆分与导出：按分类字段拆分，生成合法工作表名的独立 Excel 文件。"""
import os
import re

import pandas as pd

from data_io import write_workbook
from data_processor import _to_text, apply_formatting

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def sanitize_name(text, max_length=None):
    """将任意文本转换为合法的 Excel 工作表名或文件名。"""
    name = _INVALID_SHEET_CHARS.sub("_", _to_text(text)).strip().strip("'").strip()
    name = _INVALID_FILE_CHARS.sub("_", name)
    if not name:
        name = "未命名"
    if name.lower() == "history":
        name = "History_"
    if max_length:
        name = name[:max_length]
    return name


def is_valid_sheet_name(name):
    """检查工作表名是否合法。"""
    return (bool(name)
            and len(name) <= MAX_SHEET_NAME_LENGTH
            and not _INVALID_SHEET_CHARS.search(name)
            and not name.startswith("'")
            and not name.endswith("'"))


def _unique_name(base, used, max_length):
    """生成不与已用名称（不区分大小写）冲突的名称。"""
    candidate = base[:max_length]
    counter = 1
    while candidate.lower() in used:
        suffix = f"_{counter}"
        candidate = base[:max_length - len(suffix)] + suffix
        counter += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df, field):
    """按分类字段取值拆分数据，返回 {字段值: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    positions = {}
    for position, value in enumerate(df[field]):
        key = "缺失值" if pd.isna(value) else _to_text(value)
        positions.setdefault(key, []).append(position)
    return {key: df.iloc[indices].copy() for key, indices in positions.items()}


def export_split(df, field, output_dir, rule=None, columns=None):
    """按字段拆分并导出为独立 Excel 文件。
    返回列表，每项为 (原始字段值, 工作表名, 文件路径)。
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field)
    used_files = set()
    results = []
    for value, subset in groups.items():
        if rule is not None:
            subset = apply_formatting(subset, rule, columns)
        sheet_name = sanitize_name(value, MAX_SHEET_NAME_LENGTH)
        file_base = _unique_name(sanitize_name(value, 100), used_files, 100)
        path = os.path.join(output_dir, f"{file_base}.xlsx")
        write_workbook({sheet_name: subset}, path)
        results.append((value, sheet_name, path))
    return results
