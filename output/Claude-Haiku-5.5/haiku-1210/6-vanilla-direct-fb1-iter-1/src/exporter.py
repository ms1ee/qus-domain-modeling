"""数据拆分与导出：按分类字段拆分、独立 Excel 文件导出、CSV 批量导出。"""

import codecs
import os
import re
from typing import Callable, Dict, List, Optional, Tuple

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')

EXPORT_DELIMITERS: List[Tuple[str, str]] = [
    ("逗号 (,)", ","),
    ("分号 (;)", ";"),
    ("制表符 (Tab)", "\t"),
    ("竖线 (|)", "|"),
]


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def sanitize_sheet_name(name, existing=()) -> str:
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、避免重名）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name).strip())
    text = text.strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    taken = {str(n).lower() for n in existing}
    candidate, idx = text, 1
    while candidate.lower() in taken:
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_file_name(name) -> str:
    cleaned = _INVALID_FILE_CHARS.sub("_", str(name).strip())
    cleaned = cleaned.strip(" .")
    return cleaned[:100] if cleaned else "未命名"


def _unique_name(file_name: str, used: set) -> str:
    stem, ext = os.path.splitext(file_name)
    candidate = file_name
    idx = 1
    while candidate.lower() in used:
        candidate = f"{stem}_{idx}{ext}"
        idx += 1
    used.add(candidate.lower())
    return candidate


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据，空值归入 '空值' 组。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(column, sort=False, dropna=False):
        key = "空值" if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], group])
        else:
            groups[key] = group.copy()
    return groups


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       transform: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                       ) -> List[Tuple[str, str, str]]:
    """每个分类值输出一个独立 Excel 文件，工作表名取自分类值（已做合法化处理）。
    返回 [(文件路径, 工作表名, 原始分类值), ...]。"""
    os.makedirs(output_dir, exist_ok=True)
    used: set = set()
    results = []
    for key, group in groups.items():
        data = transform(group) if transform is not None else group
        sheet = sanitize_sheet_name(key)
        file_name = _unique_name(f"{sanitize_file_name(base_name)}_{sanitize_file_name(key)}.xlsx", used)
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append((path, sheet, key))
    return results


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig",
                     transform: Optional[Callable[[pd.DataFrame], pd.DataFrame]] = None
                     ) -> List[Tuple[str, str]]:
    """批量导出 CSV，每个分类值一个文件。返回 [(文件路径, 原始分类值), ...]。"""
    encoding = validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used: set = set()
    results = []
    for key, group in groups.items():
        data = transform(group) if transform is not None else group
        file_name = _unique_name(f"{sanitize_file_name(base_name)}_{sanitize_file_name(key)}.csv", used)
        path = os.path.join(output_dir, file_name)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        results.append((path, key))
    return results


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path
