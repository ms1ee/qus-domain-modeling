"""数据拆分与导出模块：按分类字段拆分、合法工作表名生成、Excel/CSV 批量导出。"""

import os
import re

import pandas as pd

from analysis import to_key_text
from data_processor import apply_format_rules

EMPTY_KEY = "空值"
SHEET_INVALID_PATTERN = re.compile(r'[\\/*?:\[\]]')
FILE_INVALID_PATTERN = re.compile(r'[\\/:*?"<>|\r\n\t]')
SHEET_MAX_LENGTH = 31
FILE_MAX_LENGTH = 100


def split_by_field(df, column):
    """按字段取值拆分数据集，返回 {字段值文本: 子DataFrame}，保持首次出现顺序。"""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须为表格（DataFrame）类型。")
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column].map(lambda v: EMPTY_KEY if pd.isna(v) else to_key_text(v))
    groups = {}
    for key in keys.drop_duplicates():
        groups[key] = df[keys == key].copy()
    return groups


def sanitize_sheet_name(name, max_length=SHEET_MAX_LENGTH):
    """将任意文本转换为合法的 Excel 工作表名（不含非法字符，不超过31字符）。"""
    text = SHEET_INVALID_PATTERN.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    return text[:max_length]


def _unique_names(keys, pattern, max_length, reserved=()):
    """生成互不重复（不区分大小写）的合法名称映射。"""
    used = {r.lower() for r in reserved}
    mapping = {}
    for key in keys:
        base = pattern.sub("_", str(key)).strip().strip("'")
        if not base:
            base = "Sheet"
        base = base[:max_length]
        name = base
        index = 2
        while name.lower() in used:
            suffix = f"_{index}"
            name = base[: max_length - len(suffix)] + suffix
            index += 1
        used.add(name.lower())
        mapping[key] = name
    return mapping


def export_split_excel(groups, output_dir, rules=None):
    """每个分组输出为一个独立 Excel 文件，工作表名使用合法的字段值。可选应用格式规则。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    file_names = _unique_names(list(groups.keys()), FILE_INVALID_PATTERN, FILE_MAX_LENGTH)
    paths = []
    for key, data in groups.items():
        out = apply_format_rules(data, rules) if rules else data
        path = os.path.join(output_dir, file_names[key] + ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out.to_excel(writer, sheet_name=sanitize_sheet_name(key), index=False)
        paths.append(path)
    return paths


def export_split_csv(groups, output_dir, rules=None, sep=",", encoding="utf-8-sig"):
    """每个分组批量导出为独立 CSV 文件。可选应用格式规则。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    file_names = _unique_names(list(groups.keys()), FILE_INVALID_PATTERN, FILE_MAX_LENGTH)
    paths = []
    for key, data in groups.items():
        out = apply_format_rules(data, rules) if rules else data
        path = os.path.join(output_dir, file_names[key] + ".csv")
        out.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths
