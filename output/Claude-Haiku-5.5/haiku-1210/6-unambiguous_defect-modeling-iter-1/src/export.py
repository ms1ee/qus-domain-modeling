"""数据拆分与导出模块：按字段拆分、合法工作表名生成、Excel 与 CSV 导出。"""

import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')
MAX_SHEET_NAME_LENGTH = 31
EMPTY_KEY_LABEL = "空值"
RESERVED_SHEET_NAMES = {"history"}


def sanitize_sheet_name(value, used_names: set) -> str:
    """将字段值转换为合法且唯一的 Excel 工作表名。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = EMPTY_KEY_LABEL
    name = name[:MAX_SHEET_NAME_LENGTH]
    candidate = name
    index = 1
    taken = {n.lower() for n in used_names} | RESERVED_SHEET_NAMES
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate)
    return candidate


def safe_file_name(value) -> str:
    name = INVALID_FILE_CHARS.sub("_", str(value)).strip("_")
    return name[:100] or EMPTY_KEY_LABEL


def unique_file_path(directory: str, file_name: str) -> str:
    base, ext = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{base}_{index}{ext}")
        index += 1
    return path


def split_by_field(df: pd.DataFrame, field_name: str) -> dict:
    """按字段取值拆分数据，返回 {字段值: 子数据集}。"""
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    keys = df[field_name].map(lambda v: EMPTY_KEY_LABEL if pd.isna(v) else str(v))
    groups = {}
    for key, sub in df.groupby(keys.values, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def _apply_rule(df: pd.DataFrame, rule):
    return rule.apply(df) if rule is not None else df


def export_csv(df: pd.DataFrame, path: str, encoding: str = "utf-8-sig", separator: str = ",") -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    df.to_csv(path, index=False, encoding=encoding, sep=separator)
    return path


def export_excel(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split_excel(groups: dict, output_dir: str, rule=None) -> list:
    """每个拆分组输出一个独立 Excel 文件，工作表名使用合法的字段值。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        sheet = sanitize_sheet_name(key, set())
        path = unique_file_path(output_dir, f"{safe_file_name(key)}.xlsx")
        export_excel(_apply_rule(sub, rule), path, sheet)
        paths.append(path)
    return paths


def export_split_csv(groups: dict, output_dir: str, rule=None, encoding: str = "utf-8-sig",
                     separator: str = ",") -> list:
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for key, sub in groups.items():
        path = unique_file_path(output_dir, f"{safe_file_name(key)}.csv")
        export_csv(_apply_rule(sub, rule), path, encoding, separator)
        paths.append(path)
    return paths


def export_dataframe(df: pd.DataFrame, path: str, rule=None, encoding: str = "utf-8-sig",
                     separator: str = ",") -> str:
    """按文件扩展名导出单个数据集（.xlsx 或 .csv）。"""
    ext = os.path.splitext(path)[1].lower()
    data = _apply_rule(df, rule)
    if ext == ".xlsx":
        return export_excel(data, path)
    if ext == ".csv":
        return export_csv(data, path, encoding, separator)
    raise ValueError("仅支持导出为 .xlsx 或 .csv 格式。")
