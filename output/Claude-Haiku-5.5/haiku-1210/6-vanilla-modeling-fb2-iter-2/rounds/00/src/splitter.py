"""数据拆分与导出模块：按分类字段拆分数据，并输出为独立 Excel / CSV 文件。"""

import os
import re

import pandas as pd

from excel_io import export_csv, export_excel, sanitize_sheet_name, validate_encoding

FILENAME_INVALID = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MISSING_LABEL = "缺失值"


def split_by_field(df, field) -> dict:
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    keys = df[field].map(lambda v: MISSING_LABEL if pd.isna(v) else str(v))
    groups = {}
    for key, group in df.groupby(keys, sort=True):
        groups[str(key)] = group.reset_index(drop=True)
    return groups


def plan_sheet_names(keys) -> dict:
    """为每个拆分取值规划合法且唯一的工作表名称，返回 {取值: 工作表名}。"""
    used = []
    plan = {}
    for key in keys:
        sheet = sanitize_sheet_name(key, used)
        used.append(sheet)
        plan[key] = sheet
    return plan


def _unique_path(path, used):
    base, ext = os.path.splitext(path)
    candidate = path
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}{ext}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _file_stem(key):
    stem = FILENAME_INVALID.sub("_", str(key)).strip()[:60]
    return stem or "group"


def export_split_excel(groups, output_dir, base_name, formatter=None) -> list:
    """每个取值输出一个独立 Excel 文件，工作表名称使用合法化后的取值。返回 [(文件路径, 工作表名)]。"""
    os.makedirs(output_dir, exist_ok=True)
    plan = plan_sheet_names(groups.keys())
    used_paths = set()
    created = []
    for key, df in groups.items():
        data = formatter(df) if formatter else df
        path = _unique_path(
            os.path.join(output_dir, f"{base_name}_{_file_stem(key)}.xlsx"), used_paths
        )
        export_excel({plan[key]: data}, path)
        created.append((path, plan[key]))
    return created


def export_split_csv(groups, output_dir, base_name, delimiter=",", encoding="utf-8", formatter=None) -> list:
    """每个取值输出一个独立 CSV 文件。返回文件路径列表。"""
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    used_paths = set()
    created = []
    for key, df in groups.items():
        data = formatter(df) if formatter else df
        path = _unique_path(
            os.path.join(output_dir, f"{base_name}_{_file_stem(key)}.csv"), used_paths
        )
        export_csv(data, path, delimiter=delimiter, encoding=encoding)
        created.append(path)
    return created
