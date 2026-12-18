"""数据拆分与导出模块。"""

import os
import re
from typing import Callable, Dict, List, Optional

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31
NULL_GROUP_NAME = "空值"

Formatter = Optional[Callable[[pd.DataFrame], pd.DataFrame]]


def split_by_field(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据集，返回 {取值: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column].map(lambda v: NULL_GROUP_NAME if pd.isna(v) else str(v))
    groups: Dict[str, pd.DataFrame] = {}
    for name, part in df.groupby(keys, sort=True):
        groups[str(name)] = part.reset_index(drop=True)
    return groups


def sanitize_sheet_name(name: str, used: set) -> str:
    """将取值转换为合法且唯一的 Excel 工作表名（去除非法字符、限制31字符、去重）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    base = text[:MAX_SHEET_NAME_LENGTH]
    candidate = base
    idx = 1
    while candidate.lower() in used:
        suffix = f"_{idx}"
        candidate = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    used.add(candidate.lower())
    return candidate


def _unique_file_stem(name: str, used: set) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    if not text:
        text = "文件"
    base = text[:100]
    candidate = base
    idx = 1
    while candidate.lower() in used:
        candidate = f"{base}_{idx}"
        idx += 1
    used.add(candidate.lower())
    return candidate


def _ensure_groups(groups: Dict[str, pd.DataFrame]) -> None:
    if not groups:
        raise ValueError("没有可导出的数据。")


def export_to_excel_workbook(
    groups: Dict[str, pd.DataFrame], path: str, formatter: Formatter = None
) -> Dict[str, str]:
    """将各组数据导出到同一个 Excel 工作簿，每组一个工作表。返回 {原取值: 工作表名}。"""
    _ensure_groups(groups)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    mapping: Dict[str, str] = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, part in groups.items():
            sheet = sanitize_sheet_name(name, used)
            out = formatter(part) if formatter else part
            out.to_excel(writer, sheet_name=sheet, index=False)
            mapping[name] = sheet
    return mapping


def export_to_excel_files(
    groups: Dict[str, pd.DataFrame], directory: str, formatter: Formatter = None
) -> List[str]:
    """将各组数据分别导出为独立的 Excel 文件（文件名为合法取值）。"""
    _ensure_groups(groups)
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for name, part in groups.items():
        stem = _unique_file_stem(name, used)
        path = os.path.join(directory, f"{stem}.xlsx")
        out = formatter(part) if formatter else part
        out.to_excel(path, index=False)
        paths.append(path)
    return paths


def export_to_csv_files(
    groups: Dict[str, pd.DataFrame],
    directory: str,
    encoding: str = "utf-8-sig",
    formatter: Formatter = None,
) -> List[str]:
    """将各组数据批量导出为 CSV 文件。"""
    _ensure_groups(groups)
    os.makedirs(directory, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for name, part in groups.items():
        stem = _unique_file_stem(name, used)
        path = os.path.join(directory, f"{stem}.csv")
        out = formatter(part) if formatter else part
        out.to_csv(path, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df: pd.DataFrame, path: str, formatter: Formatter = None) -> str:
    """按扩展名将 DataFrame 导出为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".xlsx", ".csv"):
        raise ValueError("导出文件仅支持 .xlsx 或 .csv 格式。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    out = formatter(df) if formatter else df
    if ext == ".xlsx":
        out.to_excel(path, index=False)
    else:
        out.to_csv(path, index=False, encoding="utf-8-sig")
    return os.path.abspath(path)
