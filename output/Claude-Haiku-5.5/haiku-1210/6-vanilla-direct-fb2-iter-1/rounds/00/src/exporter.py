"""数据拆分与导出模块。"""
import codecs
import os
import re

import pandas as pd

from .utils import AppError

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\x00-\x1f]')


def validate_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise AppError(f"不支持的编码：{encoding}") from exc


def sanitize_sheet_name(name, existing=()) -> str:
    """将取值转换为合法的Excel工作表名：去除非法字符、限制31字符、避免重名。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    existing_lower = {str(n).lower() for n in existing}
    candidate = text
    index = 1
    while candidate.lower() in existing_lower:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def _safe_filename(stem: str) -> str:
    cleaned = _INVALID_FILE_CHARS.sub("_", str(stem)).strip()
    return cleaned[:120] or "未命名"


def _unique_path(directory: str, stem: str, ext: str, used: set) -> str:
    safe = _safe_filename(stem)
    candidate = safe + ext
    index = 1
    while candidate.lower() in used:
        candidate = f"{safe}_{index}{ext}"
        index += 1
    used.add(candidate.lower())
    return os.path.join(directory, candidate)


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def split_by_column(df: pd.DataFrame, column) -> dict:
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if column not in df.columns:
        raise AppError(f"字段不存在：{column}")
    data = df.dropna(subset=[column])
    if data.empty:
        raise AppError("所选字段没有有效取值，无法拆分。")
    groups = {}
    for value, sub in data.groupby(column, sort=False):
        key = str(value)
        unique_key = key
        index = 2
        while unique_key in groups:
            unique_key = f"{key}_{index}"
            index += 1
        groups[unique_key] = sub.reset_index(drop=True)
    return groups


def export_split_to_sheets(groups: dict, path: str) -> list:
    """将拆分结果写入同一个Excel文件，每组一个工作表（工作表名为合法化后的取值）。"""
    if not groups:
        raise AppError("没有可导出的拆分结果。")
    _ensure_parent(path)
    names = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            sheet = sanitize_sheet_name(key, names)
            names.append(sheet)
            sub.to_excel(writer, sheet_name=sheet, index=False)
    return names


def export_split_to_files(groups: dict, directory: str, base_name: str = "拆分结果") -> list:
    """每组输出一个独立的Excel文件。"""
    if not groups:
        raise AppError("没有可导出的拆分结果。")
    os.makedirs(directory, exist_ok=True)
    used = set()
    paths = []
    for key, sub in groups.items():
        path = _unique_path(directory, f"{base_name}_{key}", ".xlsx", used)
        sub.to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths


def export_split_to_csv(groups: dict, directory: str, base_name: str = "拆分结果",
                        delimiter: str = ",", encoding: str = "utf-8-sig") -> list:
    """每组批量导出为CSV文件，需指定分隔符与编码。"""
    if not groups:
        raise AppError("没有可导出的拆分结果。")
    if not delimiter or len(delimiter) != 1:
        raise AppError("CSV分隔符必须为单个字符。")
    validate_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    used = set()
    paths = []
    for key, sub in groups.items():
        path = _unique_path(directory, f"{base_name}_{key}", ".csv", used)
        sub.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    _ensure_parent(path)
    df.to_excel(path, index=False, sheet_name=sanitize_sheet_name(sheet_name), engine="openpyxl")
    return path


def export_dataframe_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
                         encoding: str = "utf-8-sig") -> str:
    if not delimiter or len(delimiter) != 1:
        raise AppError("CSV分隔符必须为单个字符。")
    validate_encoding(encoding)
    _ensure_parent(path)
    df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    return path
