"""数据拆分与独立 Excel 文件导出。"""
import os
import re

import pandas as pd

from src.data_processor._utils import ensure_columns

_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(value, used_names=None):
    """将字段取值转换为合法且唯一的 Excel 工作表名称。

    规则：去除非法字符 []:*?/\\，截断到 31 个字符，空值记为"空值"，重名自动追加序号。
    """
    text = "空值" if pd.isna(value) else str(value)
    text = _INVALID_SHEET_CHARS.sub("_", text).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    if used_names is None:
        used_names = set()
    candidate = text
    idx = 1
    while candidate.lower() in {n.lower() for n in used_names}:
        suffix = f"_{idx}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    used_names.add(candidate)
    return candidate


def split_by_column(df, column):
    """按分类字段的取值拆分数据，返回 {取值: DataFrame}。"""
    ensure_columns(df, [column])
    groups = {}
    for key, sub in df.groupby(column, dropna=False, sort=False):
        groups[key] = sub.reset_index(drop=True)
    return groups


def export_split_files(groups, output_dir, base_name, formatter=None):
    """将每个分组导出为独立的 Excel 文件。

    文件名为 <base_name>_<合法取值>.xlsx，工作表名为合法取值。
    formatter 若提供，则在导出前对每个分组应用（如格式化规则）。
    返回生成的文件路径列表。
    """
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    if not base_name:
        base_name = "拆分结果"
    os.makedirs(output_dir, exist_ok=True)

    safe_base = _INVALID_FILE_CHARS.sub("_", str(base_name))
    paths = []
    used_files = set()
    for key, sub in groups.items():
        sheet = sanitize_sheet_name(key, set())
        data = formatter(sub) if formatter else sub
        safe_sheet = _INVALID_FILE_CHARS.sub("_", sheet)
        stem = f"{safe_base}_{safe_sheet}"
        candidate = f"{stem}.xlsx"
        idx = 1
        while candidate.lower() in used_files:
            candidate = f"{stem}_{idx}.xlsx"
            idx += 1
        used_files.add(candidate.lower())
        path = os.path.join(output_dir, candidate)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths
