"""数据拆分与导出模块。"""
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "空值"
_SHEET_INVALID_PATTERN = re.compile(r"[\[\]:*?/\\]")
_FILE_INVALID_PATTERN = re.compile(r'[\\/:*?"<>|]')


def category_label(value):
    """将分类值转换为可用的文本标签。"""
    if pd.isna(value):
        return EMPTY_LABEL
    return str(value)


def split_by_category(df, field):
    """按分类字段的取值拆分数据集，返回 {标签: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在")
    groups = {}
    for value, group in df.groupby(field, sort=True, dropna=False):
        label = category_label(value)
        unique_label = label
        index = 1
        while unique_label in groups:
            unique_label = f"{label}_{index}"
            index += 1
        groups[unique_label] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分结果为空")
    return groups


def sanitize_sheet_name(name, used_names):
    """生成合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    text = _SHEET_INVALID_PATTERN.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    index = 1
    while candidate.lower() in used_names:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(candidate.lower())
    return candidate


def sanitize_file_name(name):
    """生成合法的文件名。"""
    text = _FILE_INVALID_PATTERN.sub("_", str(name)).strip()
    if not text:
        text = "未命名"
    return text[:120]


def _unique_path(output_dir, stem, extension, used):
    candidate = stem
    index = 1
    while candidate.lower() in used:
        candidate = f"{stem}_{index}"
        index += 1
    used.add(candidate.lower())
    return os.path.join(output_dir, candidate + extension)


def export_split_excel(groups, output_dir, base_name):
    """每个分组输出为一个独立 Excel 文件，工作表名取合法的分组值。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    used_sheets = set()
    paths = []
    for label, group in groups.items():
        stem = sanitize_file_name(f"{base_name}_{label}")
        path = _unique_path(output_dir, stem, ".xlsx", used_files)
        sheet = sanitize_sheet_name(label, used_sheets)
        group.to_excel(path, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups, output_dir, base_name, sep=",", encoding="utf-8-sig"):
    """每个分组批量导出为 CSV 文件。"""
    os.makedirs(output_dir, exist_ok=True)
    used_files = set()
    paths = []
    for label, group in groups.items():
        stem = sanitize_file_name(f"{base_name}_{label}")
        path = _unique_path(output_dir, stem, ".csv", used_files)
        group.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe(df, path, fmt):
    """导出单个 DataFrame 为 xlsx 或 csv。"""
    fmt = fmt.lower()
    if fmt not in ("xlsx", "csv"):
        raise ValueError("导出格式仅支持 xlsx 或 csv")
    if not path.lower().endswith("." + fmt):
        path = path + "." + fmt
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if fmt == "xlsx":
        df.to_excel(path, index=False)
    else:
        df.to_csv(path, index=False, encoding="utf-8-sig")
    return path
