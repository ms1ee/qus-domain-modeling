"""数据拆分与导出模块：按分类字段拆分、合法工作表名生成、Excel/CSV 批量导出。"""
import csv
import os
import re

import pandas as pd

import data_processor

MISSING_LABEL = "空值"
MAX_SHEET_NAME_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n]')


def sanitize_sheet_name(name, used_names=None) -> str:
    """将字段值转换为合法的 Excel 工作表名：去除非法字符、限制 31 字符、避免重名。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if text.lower() == "history":
        text = "History_"
    used = {str(n).lower() for n in (used_names or [])}
    candidate = text
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def _safe_file_part(name) -> str:
    text = _ILLEGAL_FILE_CHARS.sub("_", str(name)).strip()
    return (text or "data")[:100]


def _unique_path(directory: str, file_name: str) -> str:
    base, ext = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{index}{ext}")
        index += 1
    return path


def split_by_column(df: pd.DataFrame, column: str) -> dict:
    """按字段值拆分数据，返回 {字段值: DataFrame}。空值归入 '空值' 组。"""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    keys = df[column].map(
        lambda v: MISSING_LABEL if pd.isna(v) or str(v).strip() == "" else str(v).strip())
    groups = {}
    for key in sorted(keys.unique()):
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def export_split_excel(groups: dict, output_dir: str, base_name: str, format_rules=None) -> list:
    """每个分组导出为独立 Excel 文件，工作表名使用合法化后的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, part in groups.items():
        if format_rules:
            part = data_processor.apply_format_rules(part, format_rules)
        sheet_name = sanitize_sheet_name(key)
        path = _unique_path(output_dir, f"{_safe_file_part(base_name)}_{_safe_file_part(key)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            part.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def export_csv_batch(datasets: dict, output_dir: str, base_name: str,
                     encoding: str = "utf-8-sig", sep: str = ",",
                     quote_all: bool = False, format_rules=None) -> list:
    """批量导出为 CSV 文件，返回生成的文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    quoting = csv.QUOTE_ALL if quote_all else csv.QUOTE_MINIMAL
    paths = []
    for key, df in datasets.items():
        part = data_processor.apply_format_rules(df, format_rules) if format_rules else df
        path = _unique_path(output_dir, f"{_safe_file_part(base_name)}_{_safe_file_part(key)}.csv")
        part.to_csv(path, index=False, encoding=encoding, sep=sep, quoting=quoting)
        paths.append(path)
    return paths
