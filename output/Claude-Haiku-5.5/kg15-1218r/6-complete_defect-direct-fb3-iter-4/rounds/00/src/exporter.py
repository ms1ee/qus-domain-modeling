"""数据拆分与 Excel 导出模块。"""

import os
import re
from typing import Dict, List, Optional, Set

import pandas as pd

from src import data_processor as dp

MAX_SHEET_LEN = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def _make_unique(name: str, used: Set[str], max_len: int) -> str:
    name = name[:max_len]
    candidate = name
    idx = 1
    while candidate.lower() in used:
        suffix = f"_{idx}"
        candidate = name[:max_len - len(suffix)] + suffix
        idx += 1
    used.add(candidate.lower())
    return candidate


def sanitize_sheet_name(name, used: Optional[Set[str]] = None) -> str:
    """将字段取值转换为合法的 Excel 工作表名（长度≤31，不含非法字符，名称唯一）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "空值"
    if text.lower() == "history":
        text = "History_数据"
    return _make_unique(text, used if used is not None else set(), MAX_SHEET_LEN)


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按分类字段取值拆分数据集，返回 {取值: 子数据集}。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, sub in df.groupby(column, dropna=False, sort=False):
        key = "空值" if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], sub])
        else:
            groups[key] = sub.copy()
    return groups


def export_split_files(groups: Dict[str, pd.DataFrame], output_dir: str,
                       format_config: Optional[List[dict]] = None) -> List[str]:
    """将每个分组输出为独立的 Excel 文件；工作表名使用合法化后的取值。"""
    if not groups:
        raise ValueError("没有可导出的拆分结果。")
    os.makedirs(output_dir, exist_ok=True)
    used_files: Set[str] = set()
    written: List[str] = []
    for key, sub in groups.items():
        data = dp.apply_format_config(sub, format_config) if format_config else sub
        base = _INVALID_FILE_CHARS.sub("_", key).strip() or "空值"
        file_name = _make_unique(base, used_files, 100) + ".xlsx"
        path = os.path.join(output_dir, file_name)
        sheet = sanitize_sheet_name(key)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        written.append(path)
    return written


def export_single(df: pd.DataFrame, path: str, sheet_name: str = "数据",
                  format_config: Optional[List[dict]] = None) -> str:
    """将单个数据集导出为 Excel 文件，可选应用格式化规则。"""
    data = dp.apply_format_config(df, format_config) if format_config else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
