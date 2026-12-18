"""数据拆分与导出模块：按字段拆分、Excel 工作簿/独立文件导出与 CSV 批量导出。"""

import codecs
import os
import re

import pandas as pd

from src.data_processor import apply_formatting

INVALID_NAME_CHARS = re.compile(r'[\[\]:*?/\\<>|"]')
MAX_SHEET_LENGTH = 31
MAX_FILE_NAME_LENGTH = 100
NULL_KEY = "缺失值"


def check_encoding(encoding):
    """检查编码名称是否受支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def sanitize_name(value, used=None, max_length=MAX_SHEET_LENGTH):
    """将字段值转换为合法的工作表名或文件名。

    会替换非法字符、截断长度；若提供 used 集合，则保证名称唯一（不区分大小写）。
    """
    text = INVALID_NAME_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "未命名"
    text = text[:max_length]
    if used is None:
        return text
    candidate = text
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[: max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def split_by_column(df, column):
    """按字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = {}
    values = df[column]
    for value in values.drop_duplicates():
        if pd.isna(value):
            mask = values.isna()
            key = NULL_KEY
        else:
            mask = values == value
            key = str(value)
        part = df.loc[mask].copy()
        if key in result:
            result[key] = pd.concat([result[key], part])
        else:
            result[key] = part
    return result


def _ensure_parts(parts):
    if not parts:
        raise ValueError("没有可导出的数据。")


def export_split_workbook(parts, output_path, formatting_config=None):
    """导出为单个 Excel 工作簿，每个子集对应一个工作表。

    返回 [(原始取值, 工作表名称), ...]，便于查看名称调整结果。
    """
    _ensure_parts(parts)
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    mapping = []
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for key, part in parts.items():
            sheet_name = sanitize_name(key, used)
            out = apply_formatting(part, formatting_config) if formatting_config else part
            out.to_excel(writer, sheet_name=sheet_name, index=False)
            mapping.append((key, sheet_name))
    return mapping


def export_split_files(parts, output_dir, formatting_config=None):
    """每个子集导出为独立的 Excel 文件，返回生成的文件路径列表。"""
    _ensure_parts(parts)
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    paths = []
    for key, part in parts.items():
        file_name = sanitize_name(key, used, max_length=MAX_FILE_NAME_LENGTH)
        path = os.path.join(output_dir, f"{file_name}.xlsx")
        out = apply_formatting(part, formatting_config) if formatting_config else part
        out.to_excel(path, index=False)
        paths.append(path)
    return paths


def export_csv_batch(parts, output_dir, delimiter=",", encoding="utf-8-sig", formatting_config=None):
    """批量导出为 CSV 文件，返回生成的文件路径列表。"""
    _ensure_parts(parts)
    check_encoding(encoding)
    if len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符。")
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    paths = []
    for key, part in parts.items():
        file_name = sanitize_name(key, used, max_length=MAX_FILE_NAME_LENGTH)
        path = os.path.join(output_dir, f"{file_name}.csv")
        out = apply_formatting(part, formatting_config) if formatting_config else part
        out.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
