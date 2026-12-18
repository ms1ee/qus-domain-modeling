"""数据拆分与导出模块：按字段拆分、合法工作表名生成、Excel/CSV 导出。"""

import os
import re

import pandas as pd

from src import data_processor

MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = ("history",)
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_sheet_name(name, used_names=()):
    """将任意字符串转换为合法的 Excel 工作表名（不超过31字符、不含非法字符、不重复）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    existing = {str(n).lower() for n in used_names} | set(RESERVED_SHEET_NAMES)
    candidate = text
    idx = 1
    while candidate.lower() in existing:
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_file_name(name):
    """将任意字符串转换为合法文件名。"""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip().rstrip(".")
    return text or "未命名"


def _unique_path(directory, file_name):
    base, ext = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    idx = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{idx}{ext}")
        idx += 1
    return path


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: 子DataFrame}。缺失值归入 "未知"。"""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    keys = df[column].map(
        lambda v: "未知" if pd.isna(v) else (str(v).strip() or "未知")
    )
    groups = {}
    for key, sub in df.groupby(keys, sort=True):
        groups[str(key)] = sub.copy()
    return groups


def export_split_excel(groups, output_dir, format_config=None):
    """将每个分组导出为独立 Excel 文件，工作表名使用合法的字段取值。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        data = data_processor.apply_format_config(sub, format_config)
        path = _unique_path(output_dir, sanitize_file_name(key) + ".xlsx")
        sheet_name = sanitize_sheet_name(key)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups, output_dir, format_config=None, encoding="utf-8-sig", sep=","):
    """将每个分组批量导出为 CSV 文件。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        data = data_processor.apply_format_config(sub, format_config)
        path = _unique_path(output_dir, sanitize_file_name(key) + ".csv")
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths


def export_dataframe(df, path, format_config=None, encoding="utf-8-sig", sep=","):
    """导出单个 DataFrame 为 .xlsx 或 .csv 文件。返回输出路径。"""
    data = data_processor.apply_format_config(df, format_config)
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".xlsx":
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sanitize_sheet_name("数据"), index=False)
    elif ext == ".csv":
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
    else:
        raise ValueError("仅支持导出为 .xlsx 或 .csv 文件")
    return path
