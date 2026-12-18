"""数据拆分与导出模块。"""
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]\:\*\?\/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_sheet_name(value) -> str:
    """将字段值转换为合法的 Excel 工作表名称。"""
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_NAME_LENGTH]


def _safe_file_stem(text: str) -> str:
    stem = INVALID_FILE_CHARS.sub("_", text).strip()
    return (stem or "data")[:120]


def _unique_path(out_dir: str, stem: str, extension: str, used: set) -> str:
    candidate = f"{stem}{extension}"
    index = 1
    while candidate.lower() in used or os.path.exists(os.path.join(out_dir, candidate)):
        candidate = f"{stem}_{index}{extension}"
        index += 1
    used.add(candidate.lower())
    return os.path.join(out_dir, candidate)


def split_by_field(df: pd.DataFrame, field_name: str) -> dict:
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    groups: dict[str, pd.DataFrame] = {}
    for value, subset in df.groupby(field_name, sort=False, dropna=False):
        key = "缺失值" if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], subset])
        else:
            groups[key] = subset.copy()
    return groups


def export_split_excel(groups: dict, out_dir: str, base_name: str, formatter=None):
    """每个拆分取值导出为独立 Excel 文件，工作表名称为合法化后的取值。

    返回 (文件路径列表, 名称调整提示列表)。
    """
    os.makedirs(out_dir, exist_ok=True)
    paths, notes, used = [], [], set()
    for value, subset in groups.items():
        sheet_name = sanitize_sheet_name(value)
        if sheet_name != value:
            notes.append(f"取值 '{value}' 已调整为合法工作表名 '{sheet_name}'")
        data = formatter(subset) if formatter else subset
        stem = _safe_file_stem(f"{base_name}_{sheet_name}")
        path = _unique_path(out_dir, stem, ".xlsx", used)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths, notes


def export_split_csv(groups: dict, out_dir: str, base_name: str, delimiter: str,
                     encoding: str, formatter=None) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    paths, used = [], set()
    for value, subset in groups.items():
        data = formatter(subset) if formatter else subset
        stem = _safe_file_stem(f"{base_name}_{value}")
        path = _unique_path(out_dir, stem, ".csv", used)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_excel(df: pd.DataFrame, path: str, sheet_name: str = "数据") -> str:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_dataframe_csv(df: pd.DataFrame, path: str, delimiter: str, encoding: str) -> str:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path
