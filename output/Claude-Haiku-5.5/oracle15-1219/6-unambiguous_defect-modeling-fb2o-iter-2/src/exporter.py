"""数据拆分与导出模块。"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd

from data_processor import FormattingRule

INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class ExportFile:
    file_path: str
    file_format: str
    worksheet_name: str


def sanitize_sheet_name(name, used: Optional[set] = None) -> str:
    """将字段值转换为合法的 Excel 工作表名（非法字符替换、长度 ≤ 31、不重复）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    if used is None:
        used = set()
    candidate = text
    index = 2
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_file_name(name) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip("_.")
    return text[:100] or "未命名"


def collect_groups(df: pd.DataFrame, field: Optional[str]) -> Dict[str, pd.DataFrame]:
    """按分类字段值拆分数据；field 为空时返回整体数据。"""
    if not field:
        return {"全部数据": df.reset_index(drop=True)}
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(field, dropna=False, sort=False):
        key = "空值" if pd.isna(value) else str(value)
        part = group.reset_index(drop=True)
        if key in groups:
            groups[key] = pd.concat([groups[key], part], ignore_index=True)
        else:
            groups[key] = part
    if not groups:
        raise ValueError("拆分结果为空")
    return groups


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按指定分类字段拆分数据集。"""
    return collect_groups(df, field)


def _unique_path(output_dir: str, base: str, ext: str) -> str:
    candidate = os.path.join(output_dir, f"{base}.{ext}")
    index = 2
    while os.path.exists(candidate):
        candidate = os.path.join(output_dir, f"{base}_{index}.{ext}")
        index += 1
    return candidate


def export_split_excel(df: pd.DataFrame, field: Optional[str], output_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[ExportFile]:
    """按分类字段拆分后，每组输出一个独立 Excel 文件，工作表名取字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    groups = collect_groups(df, field)
    prefix = f"{sanitize_file_name(field)}_" if field else ""
    results: List[ExportFile] = []
    for key, data in groups.items():
        output = rule.apply(data) if rule is not None else data
        sheet = sanitize_sheet_name(key)
        path = _unique_path(output_dir, f"{prefix}{sanitize_file_name(key)}", "xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            output.to_excel(writer, sheet_name=sheet, index=False)
        results.append(ExportFile(path, "xlsx", sheet))
    return results


def export_split_csv(df: pd.DataFrame, field: Optional[str], output_dir: str,
                     rule: Optional[FormattingRule] = None, delimiter: str = ",",
                     encoding: str = "utf-8-sig") -> List[ExportFile]:
    """批量导出 CSV：按字段拆分（为空则整体导出为一个 CSV）。"""
    os.makedirs(output_dir, exist_ok=True)
    groups = collect_groups(df, field)
    prefix = f"{sanitize_file_name(field)}_" if field else ""
    results: List[ExportFile] = []
    for key, data in groups.items():
        output = rule.apply(data) if rule is not None else data
        path = _unique_path(output_dir, f"{prefix}{sanitize_file_name(key)}", "csv")
        output.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        results.append(ExportFile(path, "csv", ""))
    return results


def write_dataframe(df: pd.DataFrame, path: str) -> str:
    """将数据框保存为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(path)[1].lower()
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    if ext == ".xlsx":
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name=sanitize_sheet_name("结果"), index=False)
    elif ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式")
    return path
