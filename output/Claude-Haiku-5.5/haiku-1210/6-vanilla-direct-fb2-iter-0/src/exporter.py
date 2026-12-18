"""数据拆分与导出模块：按分类字段拆分、Excel 多工作表导出、批量 CSV 导出。"""
from __future__ import annotations

import os
import re

import pandas as pd

from src.formatter import apply_format_rules

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def is_legal_sheet_name(name) -> bool:
    """判断名称是否可作为 Excel 工作表名。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if _INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def sanitize_sheet_name(name, used: set) -> str:
    """将任意字段值转换为合法且唯一的工作表名称。"""
    base = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    base = base[:MAX_SHEET_NAME_LENGTH]
    candidate = base
    index = 1
    used_lower = {u.lower() for u in used}
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
        used_lower.add(candidate.lower())
    used.add(candidate)
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据，返回 {合法工作表名: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: dict[str, pd.DataFrame] = {}
    used: set = set()
    for value, subset in df.groupby(column, sort=False, dropna=False):
        key = "空值" if pd.isna(value) else str(value)
        name = sanitize_sheet_name(key, used)
        groups[name] = subset.copy()
    if not groups:
        raise ValueError("没有可拆分的数据。")
    return groups


def export_excel(sheets: dict[str, pd.DataFrame], path: str, rules: list | None = None) -> str:
    """将多个数据集导出为一个 Excel 文件，每个数据集一个工作表。rules 为可选的格式化规则。"""
    if not sheets:
        raise ValueError("没有可导出的工作表。")
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    used: set = set()
    with pd.ExcelWriter(abs_path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            out = apply_format_rules(df, rules) if rules else df
            sheet_name = sanitize_sheet_name(name, used)
            out.to_excel(writer, sheet_name=sheet_name, index=False)
    return abs_path


def export_csv_batch(
    sheets: dict[str, pd.DataFrame],
    out_dir: str,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    rules: list | None = None,
) -> list[str]:
    """批量导出 CSV 文件，每个数据集一个文件，返回文件路径列表。"""
    if not sheets:
        raise ValueError("没有可导出的数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    os.makedirs(out_dir, exist_ok=True)
    paths: list[str] = []
    used: set = set()
    for name, df in sheets.items():
        out = apply_format_rules(df, rules) if rules else df
        base = _INVALID_FILE_CHARS.sub("_", str(name)).strip("_") or "data"
        filename = base
        index = 1
        while filename.lower() in used:
            filename = f"{base}_{index}"
            index += 1
        used.add(filename.lower())
        path = os.path.join(out_dir, f"{filename}.csv")
        out.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths
