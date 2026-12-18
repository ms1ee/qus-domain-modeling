"""数据拆分与导出模块。"""
from __future__ import annotations

import codecs
import os
from typing import Dict, Iterable, List

import pandas as pd

from .utils import MAX_SHEET_NAME_LENGTH, sanitize_file_name, sanitize_sheet_name


def _key_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_column(df: pd.DataFrame, column) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据集，返回 {取值: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: Dict[str, pd.DataFrame] = {}
    valid = df.dropna(subset=[column])
    for value, group in valid.groupby(column, sort=False):
        groups[_key_text(value)] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def build_sheet_names(keys: Iterable[str]) -> Dict[str, str]:
    """将拆分取值转换为合法且唯一的工作表名称。"""
    used = set()
    mapping: Dict[str, str] = {}
    for key in keys:
        base = sanitize_sheet_name(key)
        name = base
        index = 1
        while name.lower() in used:
            suffix = f"_{index}"
            name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
            index += 1
        used.add(name.lower())
        mapping[key] = name
    return mapping


def _unique_path(directory: str, base: str, extension: str, used: set) -> str:
    index = 0
    while True:
        name = base if index == 0 else f"{base}_{index}"
        path = os.path.join(directory, f"{name}{extension}")
        if path.lower() not in used and not os.path.exists(path):
            used.add(path.lower())
            return path
        index += 1


def _validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码格式：{encoding}") from exc
    return encoding


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str) -> List[str]:
    """将每个拆分子集导出为独立的 Excel 文件，工作表名称使用合法的字段取值。"""
    os.makedirs(out_dir, exist_ok=True)
    sheet_names = build_sheet_names(groups.keys())
    used: set = set()
    paths: List[str] = []
    for key, group in groups.items():
        sheet = sheet_names[key]
        path = _unique_path(out_dir, sanitize_file_name(sheet), ".xlsx", used)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            group.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """将数据导出为单个 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return os.path.abspath(path)


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
               encoding: str = "utf-8-sig") -> str:
    """将数据导出为 CSV 文件，需指定分隔符与编码。"""
    _validate_encoding(encoding)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return os.path.abspath(path)


def export_batch_csv(frames: Dict[str, pd.DataFrame], out_dir: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig") -> List[str]:
    """批量导出多个数据集为 CSV 文件。"""
    _validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for name, df in frames.items():
        path = _unique_path(out_dir, sanitize_file_name(name), ".csv", used)
        df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths
