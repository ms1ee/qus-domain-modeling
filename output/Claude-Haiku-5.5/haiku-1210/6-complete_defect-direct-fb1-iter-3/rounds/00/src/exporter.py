"""数据拆分与Excel导出模块。"""
import os

import pandas as pd

from .data_processor import apply_format_rules
from .utils import sanitize_filename, sanitize_sheet_name


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: 子DataFrame}，忽略缺失取值。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    parts = {}
    for value in df[column].dropna().unique():
        key = str(value)
        unique_key = key
        counter = 1
        while unique_key in parts:
            unique_key = f"{key}_{counter}"
            counter += 1
        parts[unique_key] = df[df[column] == value].copy()
    return parts


def export_split(df, column, output_dir, rules=None):
    """按字段取值拆分并导出：每个取值生成一个独立的Excel文件，工作表名即合法化后的取值。

    rules 为可选的格式化规则列表，导出前逐份应用。返回生成的文件路径列表。
    """
    parts = split_by_column(df, column)
    if not parts:
        raise ValueError(f"字段「{column}」中没有可用于拆分的有效取值。")
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_files = set()
    for value, part in parts.items():
        out_df = apply_format_rules(part, rules) if rules else part
        out_df = out_df.reset_index(drop=True)
        sheet_name = sanitize_sheet_name(value)
        base = sanitize_filename(value)
        file_name = base
        counter = 1
        while file_name.lower() in used_files:
            file_name = f"{base}_{counter}"
            counter += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, f"{file_name}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def export_dataframe(df, path, sheet_name="数据", rules=None):
    """将单个DataFrame导出为Excel文件，可选应用格式化规则。"""
    out_df = apply_format_rules(df, rules) if rules else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out_df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
