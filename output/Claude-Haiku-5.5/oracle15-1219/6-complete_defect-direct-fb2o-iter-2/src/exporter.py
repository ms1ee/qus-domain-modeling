"""数据拆分与导出模块：按分类字段拆分、检查工作表名合法性并输出 Excel 文件。"""

import os
import re

import pandas as pd

from .data_processor import apply_formatting_rules

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
NULL_LABEL = "空值"


def _is_missing(value):
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def sanitize_sheet_name(value, used=None):
    """将字段值转换为合法的 Excel 工作表名。

    去除非法字符 []:*?/\\，截断到 31 个字符，并保证在 used 集合中唯一（不区分大小写）。
    """
    text = NULL_LABEL if _is_missing(value) else str(value)
    text = INVALID_SHEET_CHARS.sub("_", text).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if used is not None:
        lowered = {name.lower() for name in used}
        candidate = text
        counter = 1
        while candidate.lower() in lowered:
            counter += 1
            suffix = f"_{counter}"
            candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        used.add(candidate)
        text = candidate
    return text


def _build_groups(df, column):
    """返回 [(原始值, 合法工作表名, 子数据框), ...]，按首次出现顺序排列。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for pos, value in enumerate(df[column].tolist()):
        label = NULL_LABEL if _is_missing(value) else value
        groups.setdefault(label, []).append(pos)
    used = set()
    result = []
    for label, positions in groups.items():
        sheet = sanitize_sheet_name(label, used)
        result.append((label, sheet, df.iloc[positions]))
    return result


def split_by_column(df, column):
    """按字段值拆分，返回 {合法工作表名: 子数据框}。"""
    return {sheet: sub for _, sheet, sub in _build_groups(df, column)}


def describe_split(df, column):
    """返回拆分预览表：原始值、工作表名、记录数、是否因合法性调整名称。"""
    rows = []
    for label, sheet, sub in _build_groups(df, column):
        original = "" if label == NULL_LABEL and False else str(label)
        rows.append({
            "原始值": original,
            "工作表名": sheet,
            "记录数": len(sub),
            "是否调整名称": "是" if sheet != original else "否",
        })
    return pd.DataFrame(rows, columns=["原始值", "工作表名", "记录数", "是否调整名称"])


def export_split(df, column, output_dir, base_name, apply_format=False, formatting_rules=None):
    """按字段拆分并为每个取值输出一个独立 Excel 文件，返回文件路径列表。"""
    source = df
    if apply_format and formatting_rules:
        source = apply_formatting_rules(df, formatting_rules)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for _, sheet, sub in _build_groups(source, column):
        file_part = INVALID_FILE_CHARS.sub("_", sheet)
        file_name = f"{INVALID_FILE_CHARS.sub('_', str(base_name))}_{file_part}.xlsx"
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_dataframe(df, path, sheet_name="结果", apply_format=False, formatting_rules=None):
    """将单个 DataFrame 导出为 Excel 文件。"""
    data = df
    if apply_format and formatting_rules:
        data = apply_formatting_rules(df, formatting_rules)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
