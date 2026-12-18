"""数据拆分与导出：按分类字段拆分、独立 Excel 文件输出、批量 CSV 导出。"""
import codecs
import os
import re

import pandas as pd

from data_processor import apply_formatting_rules
from validators import ValidationError

MAX_SHEET_NAME_LENGTH = 31
_SHEET_INVALID = re.compile(r"[\[\]\:\*\?\/\\]")
_FILE_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f\[\]]')


def is_legal_sheet_name(name):
    """检查是否为合法的 Excel 工作表名称。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _SHEET_INVALID.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def _unique_name(base, used_names, max_length):
    used = {name.lower() for name in used_names}
    candidate = base[:max_length]
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[: max_length - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_sheet_name(value, used_names=()):
    """将字段取值转换为合法且唯一的工作表名称（非法字符替换为下划线，最长 31 字符）。"""
    text = _SHEET_INVALID.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    return _unique_name(text, used_names, MAX_SHEET_NAME_LENGTH)


def sanitize_file_name(value, used_names=()):
    """将名称转换为合法且唯一的文件名（不含扩展名）。"""
    text = _FILE_INVALID.sub("_", str(value)).strip().strip(".")
    if not text:
        text = "file"
    return _unique_name(text[:100], used_names, 100)


def split_by_field(df, column):
    """按分类字段取值拆分数据，返回 [(取值字符串, 子数据集DataFrame)]，忽略缺失取值。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = []
    for value, subset in df.groupby(column, sort=False, dropna=True):
        groups.append((str(value), subset.copy()))
    if not groups:
        raise ValidationError("该字段没有可用于拆分的非空取值。")
    return groups


def build_split_sheets(groups):
    """将拆分结果映射为合法工作表名，返回 [(工作表名, 原始取值, DataFrame)]。"""
    used = []
    items = []
    for value, subset in groups:
        name = sanitize_sheet_name(value, used)
        used.append(name)
        items.append((name, value, subset))
    return items


def export_split_excel(items, output_dir, rules=None):
    """每组数据输出为独立 Excel 文件（文件内工作表名即合法的取值名称）。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_files = []
    for sheet_name, _value, subset in items:
        data = apply_formatting_rules(subset, rules) if rules else subset
        file_base = sanitize_file_name(sheet_name, used_files)
        used_files.append(file_base)
        path = os.path.join(output_dir, file_base + ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except (LookupError, TypeError):
        raise ValidationError(f"不支持的文件编码：{encoding}")
    return encoding


def export_sheets_csv(sheets, output_dir, delimiter=",", encoding="utf-8", rules=None):
    """批量导出 CSV。sheets 为 [(名称, DataFrame)]；返回文件路径列表。"""
    validate_encoding(encoding)
    if not delimiter:
        raise ValidationError("分隔符不能为空。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used = []
    for name, df in sheets:
        data = apply_formatting_rules(df, rules) if rules else df
        file_base = sanitize_file_name(name, used)
        used.append(file_base)
        path = os.path.join(output_dir, file_base + ".csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
