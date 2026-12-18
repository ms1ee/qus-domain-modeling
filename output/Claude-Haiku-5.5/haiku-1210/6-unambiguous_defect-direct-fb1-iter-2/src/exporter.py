"""数据拆分与导出模块：按分类字段拆分，导出为多工作表 Excel 或批量 CSV。"""

import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31


def sanitize_name(name, existing=(), max_length=MAX_SHEET_NAME_LENGTH):
    """将字段值转换为合法的 Excel 工作表名：替换非法字符、限制长度、避免重名。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:max_length]
    taken = {item.lower() for item in existing}
    candidate = text
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = text[:max_length - len(suffix)] + suffix
        index += 1
    return candidate


def is_valid_sheet_name(name):
    """检查工作表名是否合法。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def split_by_column(df, column):
    """按分类字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value in df[column].dropna().unique():
        groups[str(value)] = df[df[column] == value].reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有有效的取值，无法拆分。")
    return groups


def export_split_excel(groups, path):
    """将各分组分别写入同一 Excel 文件的不同工作表。返回 {工作表名: 原始取值}。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = []
    mapping = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, frame in groups.items():
            sheet = sanitize_name(key, used)
            used.append(sheet)
            frame.to_excel(writer, sheet_name=sheet, index=False)
            mapping[sheet] = key
    return mapping


def export_csv_batch(groups, directory, sep=",", encoding="utf-8-sig"):
    """将各分组批量导出为独立 CSV 文件。返回生成的文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(directory, exist_ok=True)
    used = []
    paths = []
    for key, frame in groups.items():
        base = re.sub(r'[\\/:*?"<>|]', "_", str(key)).strip() or "未命名"
        name = sanitize_name(base, used, max_length=100)
        used.append(name)
        path = os.path.join(directory, f"{name}.csv")
        frame.to_csv(path, sep=sep, index=False, encoding=encoding)
        paths.append(path)
    return paths
