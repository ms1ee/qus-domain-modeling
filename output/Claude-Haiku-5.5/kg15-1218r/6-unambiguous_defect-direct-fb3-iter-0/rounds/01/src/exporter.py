"""数据拆分与导出模块：按字段拆分、合法工作表名生成、批量导出 Excel / CSV。"""
import os
import re

import pandas as pd

import data_processor

INVALID_SHEET_CHARS = re.compile(r"[\[\]\:\*\?\/\\]")
INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_SHEET_LEN = 31


def _unique_name(base: str, used: set, max_len: int) -> str:
    """生成不与已用名称冲突（大小写不敏感）的名称，并登记到 used 中。"""
    name = base[:max_len]
    candidate = name
    lowered = {u.lower() for u in used}
    index = 1
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:max_len - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_sheet_name(value, used: set) -> str:
    """将任意值转换为合法的 Excel 工作表名（≤31 字符，不含 []:*?/\\，不重复）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if text == "":
        text = "Sheet"
    return _unique_name(text, used, MAX_SHEET_LEN)


def _sanitize_file_name(name) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return text or "未命名"


def split_by_column(df: pd.DataFrame, column: str) -> dict:
    """按字段取值拆分数据，返回 {合法化前的取值字符串: DataFrame}。"""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在")
    groups = {}
    for value, group in df.groupby(column, sort=False, dropna=False):
        key = "缺失值" if pd.isna(value) else str(value)
        groups[key] = group.reset_index(drop=True)
    return groups


def export_split_excel(groups: dict, output_dir: str, rules: list = None) -> list:
    """每个分组输出为独立 Excel 文件，工作表名使用合法化后的取值。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    paths = []
    for key, frame in groups.items():
        data = data_processor.apply_rules(frame, rules or [])
        file_base = _unique_name(_sanitize_file_name(key), used_files, 100)
        sheet = sanitize_sheet_name(key, set())
        path = os.path.join(output_dir, file_base + ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups: dict, output_dir: str, rules: list = None,
                     encoding: str = "utf-8-sig", sep: str = ",") -> list:
    """每个分组批量导出为独立 CSV 文件。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    paths = []
    for key, frame in groups.items():
        data = data_processor.apply_rules(frame, rules or [])
        file_base = _unique_name(_sanitize_file_name(key), used_files, 100)
        path = os.path.join(output_dir, file_base + ".csv")
        data.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths
