"""数据拆分与导出：按分类字段拆分、Excel 工作簿/独立文件、批量 CSV。"""
import os
import re

import pandas as pd

from .data_processor import apply_format_rules

MAX_SHEET_NAME_LEN = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def _unique_name(base, used, max_len=None):
    """在已用名称集合中保证大小写不敏感的唯一性。"""
    root = base[:max_len] if max_len else base
    name = root
    lowered = {u.lower() for u in used}
    index = 1
    while name.lower() in lowered:
        suffix = f"_{index}"
        index += 1
        keep = (max_len - len(suffix)) if max_len else len(root)
        name = root[:keep] + suffix
    return name


def legal_sheet_name(value, existing):
    """将字段值转换为合法的 Excel 工作表名（<=31字符，无非法字符，唯一）。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    return _unique_name(name, existing, MAX_SHEET_NAME_LEN)


def safe_filename(value):
    """将字段值转换为合法的文件名。"""
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return name or "空值"


def _group_key(value):
    return "空值" if pd.isna(value) else str(value)


def split_by_column(df, column):
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, sub in df.groupby(column, sort=False, dropna=False):
        key = _group_key(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], sub])
        else:
            groups[key] = sub.copy()
    return groups


def _ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def export_split_workbook(groups, path, format_rules=None):
    """将每组数据写入同一工作簿的独立工作表，工作表名使用合法字段值。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            name = legal_sheet_name(key, used)
            used.append(name)
            data = apply_format_rules(sub, format_rules) if format_rules else sub
            data.to_excel(writer, sheet_name=name, index=False)
    return path


def export_split_files(groups, directory, format_rules=None):
    """每组数据输出为独立 Excel 文件，返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    used = []
    paths = []
    for key, sub in groups.items():
        name = _unique_name(safe_filename(key), used)
        used.append(name)
        path = os.path.join(directory, f"{name}.xlsx")
        data = apply_format_rules(sub, format_rules) if format_rules else sub
        data.to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def export_csv_batch(groups, directory, sep=",", encoding="utf-8-sig", format_rules=None):
    """批量导出 CSV，返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    if not sep:
        raise ValueError("CSV 分隔符不能为空。")
    os.makedirs(directory, exist_ok=True)
    used = []
    paths = []
    for key, sub in groups.items():
        name = _unique_name(safe_filename(key), used)
        used.append(name)
        path = os.path.join(directory, f"{name}.csv")
        data = apply_format_rules(sub, format_rules) if format_rules else sub
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df, path):
    """将单个 DataFrame 导出为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(path)[1].lower()
    _ensure_parent_dir(path)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError("仅支持导出为 .xlsx 或 .csv 文件。")
    return path
