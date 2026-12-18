"""数据拆分与导出模块。"""
from __future__ import annotations

import os
import re

import pandas as pd

from src.data_processor import apply_rules

EXPORT_MODES = ("workbook", "separate")
MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_sheet_name(name: object, used: set[str]) -> str:
    """将字段值转换为合法的Excel工作表名，并保证在 used 中唯一（不区分大小写）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip()
    text = text.strip("'").strip()
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]

    lowered = {u.lower() for u in used}
    candidate = text
    idx = 1
    while candidate.lower() in lowered:
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    used.add(candidate)
    return candidate


def safe_file_name(name: object) -> str:
    """将任意文本转换为合法的文件名片段。"""
    text = _INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return text or "未命名"


def _unique_path(directory: str, base: str, ext: str, used: set[str]) -> str:
    candidate = base
    idx = 1
    while f"{candidate}{ext}".lower() in used:
        candidate = f"{base}_{idx}"
        idx += 1
    used.add(f"{candidate}{ext}".lower())
    return os.path.join(directory, f"{candidate}{ext}")


def split_by_column(df: pd.DataFrame, column: str) -> dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {取值字符串: 子数据集}，忽略缺失值。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups: dict[str, pd.DataFrame] = {}
    for value, sub in df.groupby(column, sort=False, dropna=True):
        label = str(value)
        while label in groups:
            label += "_"
        groups[label] = sub.reset_index(drop=True)
    return groups


def export_split(
    df: pd.DataFrame,
    column: str,
    output_dir: str,
    mode: str = "workbook",
    rules: list[dict] | None = None,
) -> list[str]:
    """按字段拆分并导出为Excel。

    mode:
      workbook  - 输出一个工作簿，每个字段值对应一个工作表（工作表名为合法化后的字段值）
      separate  - 每个字段值输出一个独立Excel文件，工作表名同样为合法化后的字段值
    rules 不为空时，导出前对每个子数据集应用格式化规则。
    返回生成的文件路径列表。
    """
    if mode not in EXPORT_MODES:
        raise ValueError("导出方式必须为 workbook 或 separate")

    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("拆分字段没有有效的取值")

    os.makedirs(output_dir, exist_ok=True)
    prepared = {label: apply_rules(sub, rules) for label, sub in groups.items()}

    paths: list[str] = []
    if mode == "workbook":
        path = os.path.join(output_dir, f"拆分_{safe_file_name(column)}.xlsx")
        used_sheets: set[str] = set()
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for label, sub in prepared.items():
                sheet = sanitize_sheet_name(label, used_sheets)
                sub.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    else:
        used_files: set[str] = set()
        for label, sub in prepared.items():
            path = _unique_path(output_dir, safe_file_name(label), ".xlsx", used_files)
            sheet = sanitize_sheet_name(label, set())
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                sub.to_excel(writer, sheet_name=sheet, index=False)
            paths.append(path)
    return paths
