"""数据拆分与导出模块：按字段值拆分、多工作表 Excel、独立 Excel 文件与批量 CSV 导出。"""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def split_by_column(df, column):
    """按字段值拆分数据，返回 {字段值字符串: 子数据集}。缺失值记录不参与拆分。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, subset in df.groupby(column, sort=False, dropna=True):
        groups[str(value)] = subset.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效的取值")
    return groups


def sanitize_sheet_name(name, used_names):
    """
    将字段值转换为合法的 Excel 工作表名：去除非法字符、限制 31 字符、保证唯一。
    used_names 为已使用名称列表（会被就地追加）。
    """
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    candidate = cleaned
    index = 1
    lowered = {item.lower() for item in used_names}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = cleaned[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.append(candidate)
    return candidate


def sanitize_file_name(name):
    """将字段值转换为合法的文件名主体。"""
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return cleaned[:100] or "data"


def _unique_path(folder, base, extension, used):
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return os.path.join(folder, f"{candidate}{extension}")


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")


def export_split_workbook(groups, path, transform=None):
    """
    导出为一个 Excel 文件，每个字段值对应一个工作表（名称为合法化后的字段值）。
    返回 [(字段值, 工作表名), ...]。
    """
    if not path.lower().endswith(".xlsx"):
        path = f"{path}.xlsx"
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    used = []
    mapping = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, subset in groups.items():
            data = transform(subset) if transform else subset
            sheet = sanitize_sheet_name(name, used)
            data.to_excel(writer, sheet_name=sheet, index=False)
            mapping.append((name, sheet))
    return mapping


def export_split_files(groups, folder, transform=None):
    """
    导出为多个独立 Excel 文件：文件名与工作表名均由字段值生成。
    返回生成的文件路径列表。
    """
    os.makedirs(folder, exist_ok=True)
    used_files = set()
    used_sheets = []
    paths = []
    for name, subset in groups.items():
        data = transform(subset) if transform else subset
        path = _unique_path(folder, sanitize_file_name(name), ".xlsx", used_files)
        sheet = sanitize_sheet_name(name, used_sheets)
        data.to_excel(path, sheet_name=sheet, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def export_csv_batch(groups, folder, delimiter=",", encoding="utf-8-sig", transform=None):
    """批量导出 CSV 文件，每个字段值一个文件。返回生成的文件路径列表。"""
    validate_encoding(encoding)
    if not delimiter:
        raise ValueError("分隔符不能为空")
    os.makedirs(folder, exist_ok=True)
    used = set()
    paths = []
    for name, subset in groups.items():
        data = transform(subset) if transform else subset
        path = _unique_path(folder, sanitize_file_name(name), ".csv", used)
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
