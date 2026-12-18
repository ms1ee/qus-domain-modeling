"""基于字段值的数据拆分与 Excel 导出。"""
import os
import re

import pandas as pd

from .data_processor import apply_format_config

MAX_SHEET_NAME_LENGTH = 31
MISSING_LABEL = "缺失值"
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\s]+')


def _unique_name(name, used, max_length=None):
    """保证名称在 used（不区分大小写）中唯一，并在需要时截断长度。"""
    if max_length:
        name = name[:max_length]
    candidate = name
    counter = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{counter}"
        base = name if max_length is None else name[:max_length - len(suffix)]
        candidate = f"{base}{suffix}"
        counter += 1
    used.add(candidate)
    return candidate


def make_sheet_name(value, used_names):
    """将字段值转换为合法的 Excel 工作表名称（去除非法字符、限制 31 字符、保证唯一）。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    return _unique_name(name, used_names, MAX_SHEET_NAME_LENGTH)


def make_file_name(value, used_files):
    """将字段值转换为合法的文件名（不含扩展名中的非法字符）。"""
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip("._") or "未命名"
    return _unique_name(name, used_files) + ".xlsx"


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。缺失值归入“缺失值”分组。"""
    if column not in df.columns:
        raise KeyError(f"字段“{column}”不存在。")
    keys = df[column].fillna(MISSING_LABEL).astype(str)
    parts = {}
    for value in keys.unique():
        parts[value] = df[keys == value].reset_index(drop=True)
    return parts


def export_split(df, column, output_dir, formatting_config=None):
    """按字段取值拆分并导出为多个独立 Excel 文件。

    每个取值生成一个 Excel 文件，工作表名称使用经过合法化处理的字段取值。
    返回记录列表：[{"取值", "文件", "工作表", "行数"}, ...]。
    """
    if df.empty:
        raise ValueError("数据为空，无法拆分导出。")
    if formatting_config:
        df = apply_format_config(df, formatting_config)
    if column not in df.columns:
        raise KeyError(f"字段“{column}”不存在。")
    os.makedirs(output_dir, exist_ok=True)

    parts = split_by_column(df, column)
    used_sheets = set()
    used_files = set()
    records = []
    for value, part in parts.items():
        sheet = make_sheet_name(value, used_sheets)
        file_name = make_file_name(value, used_files)
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet, index=False)
        records.append({
            "取值": value,
            "文件": path,
            "工作表": sheet,
            "行数": len(part),
        })
    return records


def export_dataframe(df, path, sheet_name="数据"):
    """将 DataFrame 导出为单个 Excel 文件，返回实际文件路径。"""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    sheet = make_sheet_name(sheet_name, set())
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet, index=False)
    return path
