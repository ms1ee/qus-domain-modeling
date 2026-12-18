"""按字段拆分数据，并导出为 Excel（独立文件）或 CSV（批量）。"""
from __future__ import annotations

import os
import re

import pandas as pd

from src import data_io
from src.data_processor import apply_formatting_rule
from src.models import FormattingRule
from src.utils import to_text

_SHEET_INVALID = re.compile(r"[\\/?*\[\]:]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|\[\]]')


def legal_sheet_name(value, used: set[str]) -> str:
    """将字段值转换为合法的 Excel 工作表名（≤31 字符，不含非法字符，不重复）。"""
    name = _SHEET_INVALID.sub("_", to_text(value)).strip().strip("'").strip()
    name = (name or "Sheet")[:31]
    candidate = name
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = name[: 31 - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def legal_file_name(value, used: set[str]) -> str:
    """将字段值转换为合法的文件名（不含非法字符，不重复）。"""
    base = _FILE_INVALID.sub("_", to_text(value)).strip().strip(".") or "文件"
    base = base[:100]
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df: pd.DataFrame, field: str) -> dict:
    """按字段取值拆分数据，返回 {字段值文本: 子数据集}；缺失值记录不参与拆分。"""
    if field not in df.columns:
        raise ValueError(f"拆分字段不存在：{field}")
    groups: dict[str, pd.DataFrame] = {}
    valid = df[df[field].notna()]
    for value, part in valid.groupby(field, sort=False):
        groups[to_text(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def export_split_excel(groups: dict, output_dir: str, rule: FormattingRule | None = None) -> list[str]:
    """每个分组输出为独立的 Excel 文件；字段值作为合法工作表名。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files: set[str] = set()
    paths: list[str] = []
    for value, part in groups.items():
        frame = apply_formatting_rule(part, rule) if rule is not None else part
        file_name = legal_file_name(value, used_files) + ".xlsx"
        sheet = legal_sheet_name(value, set())
        path = os.path.abspath(os.path.join(output_dir, file_name))
        data_io.save_excel(path, {sheet: frame})
        paths.append(path)
    return paths


def batch_export_csv(datasets: dict, output_dir: str, delimiter: str, encoding: str,
                     rule: FormattingRule | None = None) -> list[str]:
    """批量导出多个数据集为 CSV 文件，文件名取自数据集名称。"""
    if not datasets:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    used: set[str] = set()
    paths: list[str] = []
    for name, frame in datasets.items():
        data = apply_formatting_rule(frame, rule) if rule is not None else frame
        path = os.path.abspath(os.path.join(output_dir, legal_file_name(name, used) + ".csv"))
        data_io.save_csv(data, path, delimiter, encoding)
        paths.append(path)
    return paths
