"""数据拆分与 Excel 导出模块。"""
import os
import re

import pandas as pd

from analysis import require_column
from data_processor import apply_formatting_rule, value_to_text

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31


def is_legal_sheet_name(name):
    """检查字符串是否可以直接作为 Excel 工作表名。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(value):
    """将字段值转换为合法的工作表名称。"""
    text = value_to_text(value).strip()
    text = INVALID_SHEET_CHARS.sub("_", text).strip("'").strip()
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_NAME_LENGTH]


def split_dataset(df, column):
    """按字段值拆分数据集，忽略缺失值。返回 {字段值: DataFrame}。"""
    require_column(df, column)
    valid = df.dropna(subset=[column])
    groups = {}
    for value, sub in valid.groupby(column, sort=False):
        groups[value] = sub.reset_index(drop=True)
    return groups


def _safe_file_stem(stem):
    return INVALID_FILE_CHARS.sub("_", stem)


def _unique_path(output_dir, stem, used):
    path = os.path.join(output_dir, f"{stem}.xlsx")
    counter = 1
    while path in used or os.path.exists(path):
        path = os.path.join(output_dir, f"{stem}_{counter}.xlsx")
        counter += 1
    used.add(path)
    return path


def export_splits(df, column, output_dir, base_name, apply_formatting=False, rule=None):
    """按分类字段拆分并导出为多个独立 Excel 文件（每个文件一个工作表）。

    返回列表，每项为 {"filePath", "worksheetName", "rowCount", "renamed"}。
    """
    require_column(df, column)
    groups = split_dataset(df, column)
    if not groups:
        raise ValueError("拆分字段没有有效值，无法导出")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    used = set()
    for value, sub in groups.items():
        original_text = value_to_text(value)
        sheet = sanitize_sheet_name(value)
        renamed = not is_legal_sheet_name(original_text)
        out_df = apply_formatting_rule(sub, rule) if (apply_formatting and rule is not None) else sub
        stem = _safe_file_stem(f"{base_name}_{sheet}")
        path = _unique_path(output_dir, stem, used)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet, index=False)
        results.append({
            "filePath": path,
            "worksheetName": sheet,
            "rowCount": int(len(out_df)),
            "renamed": bool(renamed),
        })
    return results


def export_dataframe(df, path, sheet_name="数据"):
    """将 DataFrame 导出为单个 Excel 文件，返回实际文件路径。"""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
