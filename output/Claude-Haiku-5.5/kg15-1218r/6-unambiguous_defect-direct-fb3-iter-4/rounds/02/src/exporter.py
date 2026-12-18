"""数据拆分与导出模块：按字段拆分、Excel/CSV 导出。"""

import os
import re
from typing import Callable, Dict, List, Optional, Set

import pandas as pd

from analysis import require_column

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31
CSV_SEPARATORS = (",", ";", "\t")


def value_to_label(value) -> str:
    """将字段值转换为可用作名称的文本。"""
    try:
        if pd.isna(value):
            return "空值"
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def sanitize_sheet_name(name, used_names: Optional[Set[str]] = None) -> str:
    """生成合法的 Excel 工作表名：去除非法字符、限制长度 31、保证不重复。"""
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    base = base[:MAX_SHEET_NAME_LENGTH]
    if base.lower() == "history":
        base = "History_"
    used = {n.lower() for n in used_names} if used_names else set()
    candidate = base
    idx = 1
    while candidate.lower() in used:
        suffix = f"_{idx}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_filename(name: str) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(name)).strip(" .")[:80]
    return cleaned or "未命名"


def _unique_filename(filename: str, used: Set[str]) -> str:
    root, ext = os.path.splitext(filename)
    candidate = filename
    idx = 1
    while candidate.lower() in used:
        candidate = f"{root}_{idx}{ext}"
        idx += 1
    used.add(candidate.lower())
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据集，返回 {取值名称: 子数据集}。"""
    require_column(df, column)
    groups: Dict[str, pd.DataFrame] = {}
    for key, group in df.groupby(column, sort=False, dropna=False):
        label = value_to_label(key)
        piece = group.reset_index(drop=True)
        if label in groups:
            groups[label] = pd.concat([groups[label], piece], ignore_index=True)
        else:
            groups[label] = piece
    return groups


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str, base_name: str = "拆分结果",
                       transform: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> List[str]:
    """将每个分组导出为独立的 Excel 文件，工作表名使用合法的字段取值。"""
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    used_files: Set[str] = set()
    for label, frame in groups.items():
        data = transform(frame) if transform else frame
        filename = _unique_filename(f"{sanitize_filename(f'{base_name}_{label}')}.xlsx", used_files)
        path = os.path.join(out_dir, filename)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sanitize_sheet_name(label), index=False)
        paths.append(path)
    return paths


def export_split_csv(groups: Dict[str, pd.DataFrame], out_dir: str, base_name: str = "拆分结果",
                     sep: str = ",", encoding: str = "utf-8-sig", float_format: Optional[str] = None,
                     transform: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None) -> List[str]:
    """将每个分组批量导出为 CSV 文件。"""
    if sep not in CSV_SEPARATORS:
        raise ValueError("CSV 分隔符仅支持逗号、分号或 Tab")
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    used_files: Set[str] = set()
    for label, frame in groups.items():
        data = transform(frame) if transform else frame
        filename = _unique_filename(f"{sanitize_filename(f'{base_name}_{label}')}.csv", used_files)
        path = os.path.join(out_dir, filename)
        data.to_csv(path, index=False, sep=sep, encoding=encoding, float_format=float_format)
        paths.append(path)
    return paths


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """将数据导出为单个 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_csv(df: pd.DataFrame, path: str, sep: str = ",", encoding: str = "utf-8-sig",
               float_format: Optional[str] = None) -> str:
    """将数据导出为单个 CSV 文件。"""
    if sep not in CSV_SEPARATORS:
        raise ValueError("CSV 分隔符仅支持逗号、分号或 Tab")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, sep=sep, encoding=encoding, float_format=float_format)
    return path
