"""数据拆分与导出模块：按字段拆分、Excel 与 CSV 批量导出。"""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List, Optional, Sequence

import pandas as pd

from .data_processor import apply_format_rules, to_text

_SHEET_ILLEGAL = re.compile(r"[\\/*?:\[\]]")
_FILE_ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')
SHEET_NAME_MAX = 31


def _make_unique(base: str, used: set, max_len: int) -> str:
    base = base[:max_len] or "未命名"
    candidate = base
    idx = 2
    while candidate.lower() in used:
        suffix = f"_{idx}"
        candidate = base[: max_len - len(suffix)] + suffix
        idx += 1
    used.add(candidate.lower())
    return candidate


def sanitize_sheet_name(name: str, used: Optional[set] = None) -> str:
    """将字段取值转换为合法的 Excel 工作表名：去除非法字符、限制 31 字符、避免重名。"""
    used = set() if used is None else used
    cleaned = _SHEET_ILLEGAL.sub("_", str(name)).strip().strip("'").strip()
    return _make_unique(cleaned, used, SHEET_NAME_MAX)


def sanitize_filename(name: str) -> str:
    cleaned = _FILE_ILLEGAL.sub("_", str(name)).strip().strip(".")
    return cleaned[:100] or "未命名"


def split_by_field(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {取值文本: 子数据集}。缺失值不参与拆分。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups: Dict[str, pd.DataFrame] = {}
    for key, group in df.groupby(column, sort=False):
        groups[to_text(key)] = group.reset_index(drop=True)
    return groups


def export_excel_split(
    groups: Dict[str, pd.DataFrame],
    output_dir: str,
    rules: Optional[Sequence[dict]] = None,
) -> List[str]:
    """为每个分组输出一个独立的 Excel 文件，工作表名称取自字段取值（经合法化处理）。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for key, df in groups.items():
        data = apply_format_rules(df, rules) if rules else df
        file_name = _make_unique(sanitize_filename(key), used_files, 100) + ".xlsx"
        sheet = sanitize_sheet_name(key)
        path = os.path.join(output_dir, file_name)
        data.to_excel(path, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_excel_single(
    df: pd.DataFrame,
    path: str,
    sheet_name: str = "Sheet1",
    rules: Optional[Sequence[dict]] = None,
) -> str:
    """将单个数据集导出为一个 Excel 文件。"""
    data = apply_format_rules(df, rules) if rules else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data.to_excel(path, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return os.path.abspath(path)


def _validate_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_csv_batch(
    groups: Dict[str, pd.DataFrame],
    output_dir: str,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    rules: Optional[Sequence[dict]] = None,
) -> List[str]:
    """批量导出为 CSV 文件，每个分组一个文件，可指定分隔符与编码。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    _validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used: set = set()
    paths: List[str] = []
    for key, df in groups.items():
        data = apply_format_rules(df, rules) if rules else df
        file_name = _make_unique(sanitize_filename(key), used, 100) + ".csv"
        path = os.path.join(output_dir, file_name)
        try:
            data.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        except UnicodeEncodeError as exc:
            raise ValueError(f"编码 {encoding} 无法表示数据中的部分字符，请更换编码。") from exc
        paths.append(path)
    return paths
