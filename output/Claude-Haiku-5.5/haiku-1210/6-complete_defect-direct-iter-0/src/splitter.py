"""数据拆分与 Excel 导出模块。"""

import os
import re

import pandas as pd

from .data_processor import apply_format_config

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100
EMPTY_LABEL = "空值"


def sanitize_sheet_name(value, existing=None):
    """将取值转换为合法的 Excel 工作表名称（去除非法字符、限制长度、避免重名）。"""
    text = "" if value is None else str(value)
    text = INVALID_SHEET_CHARS.sub("_", text).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    taken = {str(name).lower() for name in (existing or [])}
    candidate = text
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_filename(value):
    """将取值转换为合法的文件名主体。"""
    text = INVALID_FILE_CHARS.sub("_", "" if value is None else str(value)).strip()
    if not text:
        text = "未命名"
    return text[:MAX_FILE_NAME_LENGTH]


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值标签: DataFrame}，空值归入 "空值" 组。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    labels = df[column].apply(
        lambda v: EMPTY_LABEL if (pd.api.types.is_scalar(v) and pd.isna(v)) else str(v))
    groups = {}
    for label in labels.unique():
        groups[label] = df[labels == label].copy()
    return groups


def export_dataframe(df, path, sheet_name="Sheet1", format_config=None):
    """将 DataFrame 导出为 Excel 文件，可选应用格式规则。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data = apply_format_config(df, format_config) if format_config else df
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_split_files(df, column, output_dir, format_config=None):
    """按分类字段拆分，每个取值输出一个独立 Excel 文件，工作表名取合法取值。

    返回生成的文件路径列表。
    """
    groups = split_by_column(df, column)
    os.makedirs(output_dir, exist_ok=True)
    used_names = set()
    paths = []
    for label, sub_df in groups.items():
        base = sanitize_filename(label)
        name = base
        index = 1
        while name.lower() in used_names:
            name = f"{base}_{index}"
            index += 1
        used_names.add(name.lower())
        path = os.path.join(output_dir, f"{name}.xlsx")
        data = apply_format_config(sub_df, format_config) if format_config else sub_df
        sheet = sanitize_sheet_name(label)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths
