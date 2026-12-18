"""数据拆分与导出模块：按字段拆分、合法工作表名处理、Excel/CSV 导出。"""

import codecs
import os
import re
from dataclasses import dataclass

import pandas as pd

from data_processor import FormattingRule

SHEET_NAME_MAX_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


@dataclass
class ExportFile:
    """导出结果记录。"""
    file_path: str
    format: str
    source_value: str = ""
    sheet_name: str = ""


def is_legal_sheet_name(name):
    """检查字符串是否可直接作为 Excel 工作表名。"""
    text = str(name)
    return (bool(text.strip()) and len(text) <= SHEET_NAME_MAX_LENGTH
            and not _ILLEGAL_SHEET_CHARS.search(text)
            and not text.startswith("'") and not text.endswith("'"))


def to_legal_sheet_name(name, used_names=()):
    """将任意字段值转换为合法且唯一的 Excel 工作表名。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:SHEET_NAME_MAX_LENGTH]
    used_lower = {str(u).lower() for u in used_names}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[:SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码: {encoding}") from exc
    return encoding


def _safe_file_stem(name):
    stem = _ILLEGAL_FILE_CHARS.sub("_", str(name)).strip()
    return (stem or "unnamed")[:100]


def _unique_path(output_dir, stem, ext, taken):
    path = os.path.join(output_dir, f"{stem}{ext}")
    index = 1
    while path in taken or os.path.exists(path):
        path = os.path.join(output_dir, f"{stem}_{index}{ext}")
        index += 1
    taken.add(path)
    return path


def _apply_rule(df, rule):
    if rule is not None and not rule.is_empty():
        return rule.apply(df)
    return df


def split_by_field(df, field_name):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field_name not in df.columns:
        raise ValueError(f"字段不存在: {field_name}")
    groups = {}
    for key, group in df.groupby(df[field_name].astype(str), sort=False):
        groups[str(key)] = group.reset_index(drop=True)
    return groups


def export_split_excel(df, field_name, output_dir, rule=None):
    """
    按字段取值拆分，每个取值输出一个独立 Excel 文件；
    工作表名使用合法化后的字段取值。返回 ExportFile 列表。
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field_name)
    results = []
    used_sheets = set()
    taken_paths = set()
    for value, group in groups.items():
        sheet = to_legal_sheet_name(value, used_sheets)
        used_sheets.add(sheet)
        path = _unique_path(output_dir, _safe_file_stem(value), ".xlsx", taken_paths)
        data = _apply_rule(group, rule)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append(ExportFile(path, "xlsx", value, sheet))
    return results


def export_split_csv(df, field_name, output_dir, delimiter=",",
                     encoding="utf-8-sig", rule=None):
    """按字段取值拆分，批量导出为 CSV 文件。返回 ExportFile 列表。"""
    check_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field_name)
    results = []
    taken_paths = set()
    for value, group in groups.items():
        path = _unique_path(output_dir, _safe_file_stem(value), ".csv", taken_paths)
        data = _apply_rule(group, rule)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        results.append(ExportFile(path, "csv", value, ""))
    return results


def export_table(df, path, fmt, delimiter=",", encoding="utf-8-sig",
                 rule=None, sheet_name="Sheet1"):
    """导出单个数据表为 xlsx 或 csv 文件，可选应用格式化规则。返回 ExportFile。"""
    if fmt not in ("xlsx", "csv"):
        raise ValueError("导出格式仅支持 xlsx 或 csv。")
    if not path.lower().endswith("." + fmt):
        path = f"{path}.{fmt}"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data = _apply_rule(df, rule)
    if fmt == "xlsx":
        sheet = to_legal_sheet_name(sheet_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        return ExportFile(path, "xlsx", "", sheet)
    check_encoding(encoding)
    data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return ExportFile(path, "csv", "", "")
