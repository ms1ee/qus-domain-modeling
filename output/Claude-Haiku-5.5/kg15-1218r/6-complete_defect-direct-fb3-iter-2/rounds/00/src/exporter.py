"""数据拆分与导出模块。"""
from __future__ import annotations

import os
import re

import pandas as pd

try:
    from . import data_processor
except ImportError:  # pragma: no cover
    import data_processor

MAX_SHEET_NAME_LEN = 31
_INVALID_CHARS = re.compile(r"[\\/?*\[\]:]")


def sanitize_name(value, max_len=MAX_SHEET_NAME_LEN):
    """将字段值转换为合法的Excel工作表名 / 文件名。"""
    if value is None or (not isinstance(value, (list, tuple)) and pd.isna(value)):
        text = "空值"
    else:
        text = str(value)
    text = _INVALID_CHARS.sub("_", text).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    return text[:max_len]


def unique_name(name, used, max_len=MAX_SHEET_NAME_LEN):
    """保证名称在已使用集合中唯一（大小写不敏感）。"""
    candidate = name[:max_len]
    i = 1
    while candidate.lower() in used:
        suffix = f"_{i}"
        candidate = name[:max_len - len(suffix)] + suffix
        i += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df, field):
    """按字段值拆分数据，返回 {合法工作表名: 子数据集}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在: {field}")
    used = set()
    groups = {}
    for value, sub in df.groupby(field, sort=False, dropna=False, observed=True):
        name = unique_name(sanitize_name(value), used)
        groups[name] = sub.copy()
    return groups


def write_workbook(df, path, sheet_name):
    """写入单工作表Excel文件，表头加粗并自动调整列宽。"""
    from openpyxl.styles import Font

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
        ws = writer.sheets[sheet_name]
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for col_cells in ws.columns:
            length = max(
                (len(str(c.value)) if c.value is not None else 0) for c in col_cells
            )
            ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 8), 60)


def export_split(df, field, output_dir, base_name="拆分结果", rules=None):
    """按字段值拆分并为每个取值输出独立Excel文件，返回文件路径列表。

    文件名为 {base_name}_{字段值}.xlsx，工作表名为合法化后的字段值。
    rules 不为空时，导出前应用格式化规则。
    """
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    paths = []
    prefix = sanitize_name(base_name or "拆分结果", max_len=60)
    for sheet_name, sub in groups.items():
        out_df = data_processor.apply_format_rules(sub, rules) if rules else sub
        stem = unique_name(f"{prefix}_{sheet_name}", used_files, max_len=100)
        path = os.path.join(output_dir, stem + ".xlsx")
        write_workbook(out_df.reset_index(drop=True), path, sheet_name)
        paths.append(os.path.abspath(path))
    return paths
