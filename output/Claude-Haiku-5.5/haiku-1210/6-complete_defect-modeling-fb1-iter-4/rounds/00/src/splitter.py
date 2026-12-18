"""数据拆分与导出模块：按分类字段拆分数据集并导出为独立 Excel 文件。"""

from __future__ import annotations

import os
from typing import Dict, List, Optional

import pandas as pd

from data_io import export_to_excel, make_file_name, make_sheet_name
from data_processor import FormattingRule, apply_formatting_rule


def split_by_field(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，空值归入“空值”分组。"""
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    column = df[field_name]
    keys = column.where(column.notna(), "空值").map(lambda v: str(v).strip() or "空值")
    groups: Dict[str, pd.DataFrame] = {}
    for key, subset in df.groupby(keys, sort=False):
        groups[str(key)] = subset.reset_index(drop=True)
    return groups


def export_split(
    df: pd.DataFrame,
    field_name: str,
    output_dir: str,
    formatting_rule: Optional[FormattingRule] = None,
    mapping: Optional[dict] = None,
) -> List[str]:
    """按字段取值拆分并导出：每个取值生成一个 Excel 文件，工作表名称即为合法化后的取值。"""
    groups = split_by_field(df, field_name)
    if not groups:
        raise ValueError("拆分字段没有可导出的数据。")
    abs_dir = os.path.abspath(output_dir)
    os.makedirs(abs_dir, exist_ok=True)
    used_files: set = set()
    paths: List[str] = []
    for value, subset in groups.items():
        if formatting_rule is not None:
            data = apply_formatting_rule(subset, formatting_rule, mapping)
        else:
            data = subset
        file_base = make_file_name(value, used_files)
        sheet_name = make_sheet_name(value, set())
        path = os.path.join(abs_dir, f"{file_base}.xlsx")
        paths.append(export_to_excel(path, {sheet_name: data}))
    return paths
