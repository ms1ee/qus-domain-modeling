"""数据拆分与导出模块：按字段拆分、合法工作表名生成与Excel写出。"""
import os
import re

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rule

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
RESERVED_SHEET_NAMES = {"history"}


def sanitize_sheet_name(name, used_names: set) -> str:
    """将字段值转换为合法且唯一的Excel工作表名（不超过31字符，不含非法字符）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if text.lower() in RESERVED_SHEET_NAMES:
        text = f"{text}_"
    candidate = text
    index = 1
    lowered = {n.lower() for n in used_names}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate)
    return candidate


def sanitize_file_name(name) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip("._")
    return text or "未命名"


def split_by_field(df: pd.DataFrame, field_name) -> dict:
    """按字段取值拆分数据集，返回 {取值字符串: 子数据集}。"""
    if field_name not in df.columns:
        raise ValueError(f"字段 '{field_name}' 不存在")
    result = {}
    for value, group in df.groupby(field_name, sort=False, dropna=False):
        key = "空值" if pd.isna(value) else str(value)
        unique_key = key
        index = 2
        while unique_key in result:
            unique_key = f"{key}_{index}"
            index += 1
        result[unique_key] = group.copy()
    return result


def write_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split_files(df: pd.DataFrame, field_name, output_dir: str, base_name: str,
                       rule: FormattingRule | None = None) -> list:
    """按字段值拆分并为每个取值生成独立的Excel文件，工作表名使用合法的字段取值。"""
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field_name)
    used_file_names = set()
    paths = []
    for value_key, group in groups.items():
        data = apply_formatting_rule(group, rule) if rule is not None else group
        file_stem = f"{sanitize_file_name(base_name)}_{sanitize_file_name(value_key)}"
        file_name = f"{file_stem}.xlsx"
        index = 2
        while file_name.lower() in used_file_names:
            file_name = f"{file_stem}_{index}.xlsx"
            index += 1
        used_file_names.add(file_name.lower())
        path = os.path.join(output_dir, file_name)
        sheet_name = sanitize_sheet_name(value_key, set())
        write_excel(data, path, sheet_name)
        paths.append(path)
    return paths
