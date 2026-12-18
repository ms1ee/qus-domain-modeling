"""数据拆分与导出模块：按分类字段拆分、拆分导出为多个 Excel 文件、批量导出 CSV。"""

import os
import re

import pandas as pd

from formatter import FormattingRule, apply_formatting_rule
from utils import safe_filename, unique_name, validate_encoding

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31


def split_by_field(df: pd.DataFrame, field: str) -> dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据集，返回 {取值: 子数据集}。空值归入“空值”组。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    groups: dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def sanitize_sheet_name(value, used: set) -> str:
    """将取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not cleaned:
        cleaned = "Sheet"
    if cleaned.lower() == "history":
        cleaned = "History_"
    return unique_name(cleaned, used, max_len=MAX_SHEET_NAME_LENGTH)


def export_split_to_excel(groups: dict[str, pd.DataFrame], out_dir: str,
                          rule: FormattingRule | None = None) -> list[str]:
    """将每个分组导出为独立的 Excel 文件，工作表名使用合法的字段取值。"""
    os.makedirs(out_dir, exist_ok=True)
    used_files: set = set()
    paths: list[str] = []
    for value, data in groups.items():
        file_name = unique_name(safe_filename(value), used_files) + ".xlsx"
        path = os.path.join(out_dir, file_name)
        sheet = sanitize_sheet_name(value, set())
        output = apply_formatting_rule(data, rule) if rule else data
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            output.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_to_csv(groups: dict[str, pd.DataFrame], out_dir: str, delimiter: str,
                        encoding: str, rule: FormattingRule | None = None) -> list[str]:
    """将每个分组批量导出为 CSV 文件，支持指定分隔符与编码。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    used_files: set = set()
    paths: list[str] = []
    for value, data in groups.items():
        file_name = unique_name(safe_filename(value), used_files) + ".csv"
        path = os.path.join(out_dir, file_name)
        output = apply_formatting_rule(data, rule) if rule else data
        output.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_csv(df: pd.DataFrame, path: str, delimiter: str, encoding: str) -> str:
    """将单个数据集导出为 CSV 文件。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path
