"""数据拆分与导出模块。"""
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_sheet_name(value, used_names=None):
    """将字段取值转换为合法的 Excel 工作表名（长度≤31，不含 \\ / * ? : [ ]，唯一）。"""
    used = {u.lower() for u in (used_names or set())}
    name = _SHEET_INVALID.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    if name.lower() == "history":
        name = "History_"
    name = name[:MAX_SHEET_NAME_LENGTH]
    base = name
    counter = 1
    while name.lower() in used:
        suffix = f"_{counter}"
        name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        counter += 1
    return name


def safe_file_name(text):
    """将文本转换为合法的文件名片段。"""
    name = _FILE_INVALID.sub("_", str(text)).strip()
    return name or "result"


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: 子 DataFrame}。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, group in df.groupby(column, sort=False, dropna=True):
        key = str(value)
        unique_key = key
        counter = 1
        while unique_key in groups:
            unique_key = f"{key}_{counter}"
            counter += 1
        groups[unique_key] = group.reset_index(drop=True)
    return groups


def export_split_workbook(groups, path, formatter=None):
    """将各分组导出为同一个 Excel 工作簿的不同工作表。返回 {原始取值: 工作表名}。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    mapping = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for original, data in groups.items():
            sheet = sanitize_sheet_name(original, used)
            used.add(sheet.lower())
            mapping[original] = sheet
            out = formatter(data) if formatter else data
            out.to_excel(writer, sheet_name=sheet, index=False)
    return mapping


def export_split_files(groups, out_dir, formatter=None):
    """将各分组分别导出为独立的 Excel 文件。返回生成的文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for original, data in groups.items():
        base = safe_file_name(original)
        name = base
        counter = 1
        while name.lower() in used:
            name = f"{base}_{counter}"
            counter += 1
        used.add(name.lower())
        path = os.path.join(out_dir, f"{name}.xlsx")
        out = formatter(data) if formatter else data
        out.to_excel(path, index=False)
        paths.append(path)
    return paths


def export_result(df, path):
    """将单个结果表导出为 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_excel(path, index=False)
    return path
