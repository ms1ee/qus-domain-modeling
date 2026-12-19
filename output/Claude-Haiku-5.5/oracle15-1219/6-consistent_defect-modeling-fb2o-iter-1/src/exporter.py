"""数据拆分与导出模块：按字段拆分数据，导出为独立Excel文件或批量CSV。"""
import codecs
import os
import re

import pandas as pd

from data_io import is_blank_series
from data_processor import apply_formatting_rule

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
MAX_SHEET_NAME_LENGTH = 31
MAX_STEM_LENGTH = 100


def validate_encoding(encoding: str) -> str:
    """校验编码名称是否受支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def validate_delimiter(delimiter: str) -> str:
    """校验分隔符。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if "\n" in delimiter or "\r" in delimiter:
        raise ValueError("分隔符不能包含换行符。")
    return delimiter


def sanitize_sheet_name(value, used_names=None) -> str:
    """将字段取值转换为合法的Excel工作表名（去除非法字符、限制长度、保证唯一）。"""
    used = used_names if used_names is not None else set()
    text = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    base = text[:MAX_SHEET_NAME_LENGTH]
    name = base
    index = 1
    lowered = {item.lower() for item in used}
    while name.lower() in lowered:
        suffix = f"_{index}"
        name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(name)
    return name


def sanitize_file_stem(text: str) -> str:
    """将文本转换为合法的文件名主干。"""
    stem = INVALID_FILE_CHARS.sub("_", str(text)).strip().strip(".")
    return (stem or "export")[:MAX_STEM_LENGTH]


def _unique_file_path(directory: str, stem: str, extension: str) -> str:
    path = os.path.join(directory, f"{stem}{extension}")
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{index}{extension}")
        index += 1
    return path


def split_by_field(df, field) -> dict:
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}，忽略缺失取值。"""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    valid = df[~is_blank_series(df[field])]
    if valid.empty:
        raise ValueError("拆分字段没有有效取值。")
    result = {}
    for value, group in valid.groupby(field, sort=False):
        result[str(value)] = group.reset_index(drop=True)
    return result


def export_split_excel(splits: dict, output_dir: str, base_name: str, formatting_rule=None) -> list:
    """每个拆分分组导出为一个独立Excel文件，工作表名使用合法的字段取值。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for value, frame in splits.items():
        data = apply_formatting_rule(frame, formatting_rule) if formatting_rule else frame
        sheet_name = sanitize_sheet_name(value)
        stem = sanitize_file_stem(f"{base_name}_{value}")
        path = _unique_file_path(output_dir, stem, ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(path)
    return paths


def export_split_csv(splits: dict, output_dir: str, base_name: str, delimiter: str,
                     encoding: str, formatting_rule=None) -> list:
    """每个拆分分组批量导出为CSV文件。返回文件路径列表。"""
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for value, frame in splits.items():
        data = apply_formatting_rule(frame, formatting_rule) if formatting_rule else frame
        stem = sanitize_file_stem(f"{base_name}_{value}")
        path = _unique_file_path(output_dir, stem, ".csv")
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
