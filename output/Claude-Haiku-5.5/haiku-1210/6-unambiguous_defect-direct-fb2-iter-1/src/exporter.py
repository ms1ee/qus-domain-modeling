"""数据拆分与导出模块：按分类字段拆分、合法工作表名生成、Excel/CSV 导出。"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from data_processor import apply_format_rules

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def sanitize_sheet_name(name: Any, used: Optional[set] = None) -> str:
    """将任意文本转换为合法的 Excel 工作表名（≤31字符，不含 \\ / ? * [ ] :，不重复）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    if text.lower() == "history":
        text = "History_"
    text = text[:MAX_SHEET_NAME_LENGTH]
    used = used if used is not None else set()
    candidate = text
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
        lowered = {item.lower() for item in used}
    used.add(candidate)
    return candidate


def sanitize_file_name(name: str) -> str:
    """将文本转换为合法文件名。"""
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return (cleaned or "未命名")[:120]


def _group_label(key: Any) -> str:
    if isinstance(key, tuple):
        key = key[0]
    if pd.isna(key):
        return "空值"
    if isinstance(key, float) and key.is_integer():
        return str(int(key))
    return str(key)


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按分类字段取值拆分数据，返回 {取值标签: 子数据集}。"""
    if column not in df.columns:
        raise ValueError(f"字段「{column}」不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    for key, frame in df.groupby(column, dropna=False, sort=False):
        label = _group_label(key)
        if label in groups:
            groups[label] = pd.concat([groups[label], frame], ignore_index=True)
        else:
            groups[label] = frame.reset_index(drop=True)
    if not groups:
        raise ValueError("没有可拆分的数据。")
    return groups


def _unique_path(directory: str, file_name: str, used: set) -> str:
    stem, ext = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    index = 1
    while path in used or os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{index}{ext}")
        index += 1
    used.add(path)
    return path


def export_split_to_excel(df: pd.DataFrame, column: str, output_dir: str, base_name: str,
                          format_rules: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """按分类字段拆分，每个取值输出一个独立 Excel 文件，工作表名为合法的字段取值。"""
    groups = split_by_column(df, column)
    os.makedirs(output_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for label, frame in groups.items():
        data = apply_format_rules(frame, format_rules) if format_rules else frame
        sheet_name = sanitize_sheet_name(label, set())
        file_name = sanitize_file_name(f"{base_name}_{label}") + ".xlsx"
        path = _unique_path(output_dir, file_name, used)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(os.path.abspath(path))
    return paths


def export_single_excel(df: pd.DataFrame, path: str, sheet_name: str = "数据",
                        format_rules: Optional[List[Dict[str, Any]]] = None) -> str:
    """将数据导出为单个 Excel 文件。"""
    data = apply_format_rules(df, format_rules) if format_rules else df
    abs_path = os.path.abspath(os.path.expanduser(path))
    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
    sheet = sanitize_sheet_name(sheet_name, set())
    with pd.ExcelWriter(abs_path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet, index=False)
    return abs_path


def export_frames_csv(frames: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                      sep: str = ",", encoding: str = "utf-8-sig",
                      format_rules: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """批量导出多个数据集为 CSV 文件，返回生成的文件路径列表。"""
    if not frames:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for label, frame in frames.items():
        data = apply_format_rules(frame, format_rules) if format_rules else frame
        file_name = sanitize_file_name(f"{base_name}_{label}") + ".csv"
        path = _unique_path(output_dir, file_name, used)
        data.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths


def export_split_to_csv(df: pd.DataFrame, column: str, output_dir: str, base_name: str,
                        sep: str = ",", encoding: str = "utf-8-sig",
                        format_rules: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """按分类字段拆分后批量导出为 CSV。"""
    groups = split_by_column(df, column)
    return export_frames_csv(groups, output_dir, base_name, sep, encoding, format_rules)
