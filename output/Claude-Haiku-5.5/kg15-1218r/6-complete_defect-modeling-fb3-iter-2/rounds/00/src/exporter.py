"""数据拆分与导出：按字段取值拆分数据集，并输出为独立的 Excel 文件。"""
from __future__ import annotations

import os
import re

import pandas as pd

from src.data_processor import FormattingRule, apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_LENGTH = 31


def sanitize_sheet_name(value, used_names=()) -> str:
    """将字段取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、避免重名）。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_LENGTH]
    used = {n.lower() for n in used_names}
    candidate = name
    i = 1
    while candidate.lower() in used:
        suffix = f"_{i}"
        candidate = name[:MAX_SHEET_LENGTH - len(suffix)] + suffix
        i += 1
    return candidate


def _sanitize_file_part(value) -> str:
    text = re.sub(r'[\\/:*?"<>|\s]+', "_", str(value)).strip("_")
    return text[:80] or "空值"


def split_dataframe(df: pd.DataFrame, field: str) -> dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，空值记为“空值”。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    labels = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    return {label: df[(labels == label).to_numpy()].copy() for label in labels.unique()}


def export_split(df: pd.DataFrame, field: str, output_dir: str, base_name: str,
                 rule: FormattingRule | None = None) -> list[dict]:
    """
    按字段取值拆分并导出为多个独立 Excel 文件。
    每个文件命名为 '<前缀>_<取值>.xlsx'，工作表名使用合法化后的取值。
    返回 [{'filePath', 'sheetName', 'rows'}, ...]。
    """
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    os.makedirs(output_dir, exist_ok=True)
    groups = split_dataframe(df, field)
    results: list[dict] = []
    used_files: set[str] = set()
    for label, sub in groups.items():
        if rule is not None:
            sub = apply_formatting_rule(sub, rule)
        sheet = sanitize_sheet_name(label)
        file_name = f"{_sanitize_file_part(base_name)}_{_sanitize_file_part(label)}.xlsx"
        stem, counter = os.path.splitext(file_name)[0], 1
        while file_name.lower() in used_files:
            file_name = f"{stem}_{counter}.xlsx"
            counter += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"filePath": path, "sheetName": sheet, "rows": len(sub)})
    return results
