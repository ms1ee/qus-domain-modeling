"""数据拆分与导出模块：按分类字段拆分，导出为 Excel 或 CSV。"""

import codecs
import os

import pandas as pd

import data_processor as dp
from utils import sanitize_filename, sanitize_sheet_name

MAX_SPLIT_GROUPS = 200


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码格式: {encoding}") from exc
    return encoding


def split_by_field(df, column):
    """按分类字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    dp.require_column(df, column)
    groups = {}
    for value, group in df.groupby(column, sort=False, dropna=True):
        groups[str(value)] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def _unique_base(name, used):
    base = sanitize_filename(name)
    candidate = base
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate)
    return candidate


def _ensure_dir(directory):
    if not directory:
        raise ValueError("导出目录不能为空。")
    os.makedirs(directory, exist_ok=True)


def export_split_excel(groups, output_dir, formatter=None):
    """每个分组输出一个独立 Excel 文件，工作表名使用合法化后的分类取值。

    formatter: 可选的 DataFrame -> DataFrame 函数，用于应用格式化规则。
    返回 [{"category", "file", "sheet"}, ...]。
    """
    _ensure_dir(output_dir)
    results = []
    used_files = set()
    for category, group in groups.items():
        data = formatter(group) if formatter else group
        sheet = sanitize_sheet_name(category)
        filename = _unique_base(category, used_files) + ".xlsx"
        path = os.path.join(output_dir, filename)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"category": category, "file": path, "sheet": sheet})
    return results


def export_split_csv(groups, output_dir, delimiter=",", encoding="utf-8-sig"):
    """每个分组批量导出为 CSV 文件，返回文件路径列表。"""
    _ensure_dir(output_dir)
    validate_encoding(encoding)
    paths = []
    used_files = set()
    for category, group in groups.items():
        filename = _unique_base(category, used_files) + ".csv"
        path = os.path.join(output_dir, filename)
        group.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_excel(df, path, sheet_name="数据"):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return path


def export_dataframe_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    validate_encoding(encoding)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path
