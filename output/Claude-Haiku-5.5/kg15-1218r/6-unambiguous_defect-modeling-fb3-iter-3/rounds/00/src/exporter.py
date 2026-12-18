"""数据拆分与导出模块。"""
import os
from dataclasses import dataclass

import pandas as pd

INVALID_SHEET_CHARS = "[]:*?/\\"
INVALID_FILE_CHARS = '\\/:*?"<>|'
MAX_SHEET_NAME_LENGTH = 31
DEFAULT_SHEET_NAME = "Sheet"


@dataclass
class ExportFile:
    """导出文件记录：文件名（路径）、格式、工作表名。"""
    file_name: str
    format: str
    sheet_name: str = ""


def is_legal_sheet_name(name):
    """检查字段值是否可直接作为 Excel 工作表名。"""
    text = str(name)
    if not text.strip():
        return False
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False
    if any(ch in INVALID_SHEET_CHARS for ch in text):
        return False
    if text.startswith("'") or text.endswith("'"):
        return False
    return True


def make_sheet_name(name, used_names):
    """将字段值转换为合法且唯一的工作表名。"""
    text = str(name).strip() or DEFAULT_SHEET_NAME
    text = "".join("_" if ch in INVALID_SHEET_CHARS else ch for ch in text)
    text = text.strip("'") or DEFAULT_SHEET_NAME
    text = text[:MAX_SHEET_NAME_LENGTH]
    lowered = {n.lower() for n in used_names}
    candidate = text
    index = 1
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def make_file_stem(name):
    """将字段值转换为合法的文件名主体。"""
    text = "".join(
        "_" if (ch in INVALID_FILE_CHARS or ord(ch) < 32) else ch for ch in str(name)
    ).strip()
    return text[:100] or "group"


def unique_path(path):
    """若文件已存在，则追加序号避免覆盖。"""
    base, ext = os.path.splitext(path)
    candidate = path
    index = 1
    while os.path.exists(candidate):
        candidate = f"{base}_{index}{ext}"
        index += 1
    return candidate


def split_by_field(df, field_name):
    """按分类字段取值拆分数据，返回 {组名: DataFrame}。缺失值归入「缺失值」组。"""
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    labels = df[field_name].map(lambda v: "缺失值" if pd.isna(v) else str(v))
    groups = {}
    for label, sub in df.groupby(labels, sort=False):
        groups[str(label)] = sub.reset_index(drop=True)
    return groups


def write_excel_workbook(groups, file_path):
    """将所有分组写入一个 Excel 文件，每组一个工作表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    used = []
    exported = []
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        for label, sub in groups.items():
            sheet = make_sheet_name(label, used)
            used.append(sheet)
            sub.to_excel(writer, sheet_name=sheet, index=False)
            exported.append(ExportFile(os.path.abspath(file_path), "xlsx", sheet))
    return exported


def write_excel_per_group(groups, directory):
    """每组单独导出为一个 Excel 文件，文件名取自分组值。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    exported = []
    for label, sub in groups.items():
        path = unique_path(os.path.join(directory, make_file_stem(label) + ".xlsx"))
        sheet = make_sheet_name(label, [])
        sub.to_excel(path, sheet_name=sheet, index=False)
        exported.append(ExportFile(path, "xlsx", sheet))
    return exported


def write_csv_per_group(groups, directory, encoding="utf-8-sig", sep=","):
    """每组单独导出为一个 CSV 文件。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    exported = []
    for label, sub in groups.items():
        path = unique_path(os.path.join(directory, make_file_stem(label) + ".csv"))
        sub.to_csv(path, index=False, encoding=encoding, sep=sep)
        exported.append(ExportFile(path, "csv", ""))
    return exported
