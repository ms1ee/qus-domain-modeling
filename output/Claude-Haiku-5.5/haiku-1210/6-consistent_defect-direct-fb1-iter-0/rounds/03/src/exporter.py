"""数据拆分与导出模块：按字段拆分导出Excel、批量导出CSV。"""

import os
import re

import pandas as pd

from src.analysis import ensure_column
from src.format_ops import apply_rules

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>"|]')
MAX_SHEET_LEN = 31


def legal_sheet_name(value, used=()) -> str:
    """将取值转换为合法的 Excel 工作表名（≤31字符，不含 []:*?/\\，不以单引号首尾，且不与已用名称重复）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    text = text[:MAX_SHEET_LEN].strip() or "Sheet"
    existing = {u.lower() for u in used}
    candidate = text
    idx = 1
    while candidate.lower() in existing:
        idx += 1
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_LEN - len(suffix)] + suffix
    return candidate


def is_legal_sheet_name(name: str) -> bool:
    """检查工作表名称是否合法。"""
    if not name or len(name) > MAX_SHEET_LEN:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    return not (name.startswith("'") or name.endswith("'"))


def split_by_field(df, field) -> dict:
    """按字段取值拆分数据，返回 {合法名称: 子DataFrame}。缺失值归入“空值”分组。"""
    ensure_column(df, field)
    groups = {}
    used = []
    for value, group in df.groupby(field, sort=False, dropna=False):
        label = "空值" if pd.isna(value) else str(value)
        name = legal_sheet_name(label, used)
        used.append(name)
        groups[name] = group.reset_index(drop=True)
    return groups


def export_split_to_excel(df, field, out_dir, rules=None) -> list:
    """按字段拆分，每个取值生成一个独立 Excel 文件，工作表名与文件名均为合法名称。"""
    os.makedirs(out_dir, exist_ok=True)
    groups = split_by_field(df, field)
    paths = []
    for name, sub in groups.items():
        if rules:
            sub = apply_rules(sub, rules)
        file_name = _INVALID_FILE_CHARS.sub("_", name) + ".xlsx"
        path = os.path.join(out_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=name, index=False)
        paths.append(path)
    return paths


def export_csv(df, path, delimiter=",", encoding="utf-8-sig") -> str:
    """导出单个 CSV 文件。"""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def batch_export_csv(datasets, out_dir, delimiter=",", encoding="utf-8-sig", rules=None) -> list:
    """批量导出多个数据集为 CSV 文件，返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name, df in datasets.items():
        data = apply_rules(df, rules) if rules else df
        file_name = _INVALID_FILE_CHARS.sub("_", re.sub(r"[\\/:*?]", "_", str(name))) + ".csv"
        path = os.path.join(out_dir, file_name)
        export_csv(data, path, delimiter, encoding)
        paths.append(path)
    return paths
