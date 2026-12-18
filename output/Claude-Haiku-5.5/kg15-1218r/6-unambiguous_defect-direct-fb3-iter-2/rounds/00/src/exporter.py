"""数据拆分与导出：按字段拆分、合法工作表名生成、Excel/CSV 批量导出。"""

import os
import re
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_LEN = 31
MAX_FILE_NAME_LEN = 100


def _label(value) -> str:
    if pd.isna(value):
        return "(空)"
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def sanitize_sheet_name(name: str, used: Optional[set] = None) -> str:
    """将任意文本转换为合法的 Excel 工作表名（不超过 31 字符，不含非法字符，不重复）。"""
    text = SHEET_INVALID.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_LEN]
    if used is None:
        return text
    base = text
    candidate = text
    i = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{i}"
        candidate = base[:MAX_SHEET_LEN - len(suffix)] + suffix
        i += 1
    return candidate


def sanitize_filename(name: str) -> str:
    """将任意文本转换为合法的文件名。"""
    text = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name)).strip()
    return text[:MAX_FILE_NAME_LEN] or "分组"


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按字段值拆分数据集，返回 {字段值文本: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, part in df.groupby(column, sort=False, dropna=False):
        key = _label(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], part])
        else:
            groups[key] = part.copy()
    return groups


def _unique_path(directory: str, base_name: str, ext: str, used: set) -> str:
    name = base_name
    i = 1
    while name.lower() in used:
        name = f"{base_name}_{i}"
        i += 1
    used.add(name.lower())
    return os.path.join(directory, name + ext)


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str,
                       formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> List[str]:
    """每个分组导出为一个独立的 Excel 文件，工作表名使用合法化后的字段值。返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    used_files: set = set()
    used_sheets: set = set()
    for key, data in groups.items():
        if formatter is not None:
            data = formatter(data)
        sheet = sanitize_sheet_name(key, used_sheets)
        used_sheets.add(sheet)
        path = _unique_path(out_dir, sanitize_filename(key), ".xlsx", used_files)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups: Dict[str, pd.DataFrame], out_dir: str,
                     encoding: str = "utf-8-sig", sep: str = ",",
                     formatter: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> List[str]:
    """每个分组导出为一个 CSV 文件。返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    used_files: set = set()
    for key, data in groups.items():
        if formatter is not None:
            data = formatter(data)
        path = _unique_path(out_dir, sanitize_filename(key), ".csv", used_files)
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths
