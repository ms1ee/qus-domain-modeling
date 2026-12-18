"""数据拆分与导出模块：按字段拆分、Excel 与 CSV 导出。"""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List, Optional

import pandas as pd

from src.data_processor import apply_format_rules

MAX_SHEET_NAME_LENGTH = 31
SPLIT_MODES = ("files", "sheets")
_INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def legal_sheet_name(value, used: set) -> str:
    """将字段取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    lowered_used = {item.lower() for item in used}
    while candidate.lower() in lowered_used:
        suffix = f"_{index}"
        candidate = name[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def safe_file_stem(text) -> str:
    stem = _INVALID_FILE_CHARS.sub("_", str(text)).strip()
    return stem or "data"


def _unique_path(directory: str, stem: str, extension: str) -> str:
    path = os.path.join(directory, stem + extension)
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{index}{extension}")
        index += 1
    return path


def _prepare(df: pd.DataFrame, rules: Optional[dict]) -> pd.DataFrame:
    if rules:
        return apply_format_rules(df, rules)
    return df.copy()


def _check_encoding(encoding: str) -> None:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的文件编码：{encoding}") from exc


def split_by_field(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {取值字符串: 子数据集}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: Dict[str, pd.DataFrame] = {}
    valid = df[df[column].notna()]
    for key, group in valid.groupby(column, sort=True):
        name = str(key)
        if name in groups:
            groups[name] = pd.concat([groups[name], group])
        else:
            groups[name] = group
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    return {name: group.reset_index(drop=True) for name, group in groups.items()}


def export_split_workbooks(df: pd.DataFrame, column: str, out_dir: str, base_name: str,
                           mode: str = "files", rules: Optional[dict] = None) -> List[dict]:
    """按字段取值拆分并导出 Excel。

    mode='files'：每个取值输出一个独立 Excel 文件，工作表名为合法的取值名称；
    mode='sheets'：所有取值输出到同一工作簿的不同工作表。
    返回每个分组的导出信息列表：{value, sheet, path, rows}。
    """
    if mode not in SPLIT_MODES:
        raise ValueError("不支持的拆分导出模式。")
    groups = split_by_field(df, column)
    os.makedirs(out_dir, exist_ok=True)
    results: List[dict] = []
    if mode == "files":
        for value, group in groups.items():
            prepared = _prepare(group, rules)
            sheet = legal_sheet_name(value, set())
            path = _unique_path(out_dir, safe_file_stem(f"{base_name}_{value}"), ".xlsx")
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                prepared.to_excel(writer, sheet_name=sheet, index=False)
            results.append({"value": value, "sheet": sheet, "path": path, "rows": len(prepared)})
    else:
        path = _unique_path(out_dir, safe_file_stem(base_name), ".xlsx")
        used: set = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for value, group in groups.items():
                sheet = legal_sheet_name(value, used)
                prepared = _prepare(group, rules)
                prepared.to_excel(writer, sheet_name=sheet, index=False)
                results.append({"value": value, "sheet": sheet, "path": path, "rows": len(prepared)})
    return results


def export_csv_batch(datasets: Dict[str, pd.DataFrame], out_dir: str, delimiter: str,
                     encoding: str, rules: Optional[dict] = None) -> List[str]:
    """批量导出 CSV 文件，每个数据集一个文件，返回文件路径列表。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if len(delimiter) != 1:
        raise ValueError("CSV 导出的分隔符必须为单个字符。")
    _check_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    for name, df in datasets.items():
        path = _unique_path(out_dir, safe_file_stem(name), ".csv")
        _prepare(df, rules).to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
