"""数据拆分与导出模块：按字段拆分、工作表名合法性校验、Excel/CSV 批量导出。"""

import os
import re
from dataclasses import dataclass
from typing import Optional

import pandas as pd

INVALID_SHEET_CHARS = "[]:*?/\\"
MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}
INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MISSING_LABEL = "缺失值"
SUPPORTED_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")


@dataclass
class ExportOptions:
    apply_formatting: bool = False
    encoding: str = "utf-8-sig"
    csv_delimiter: str = ","


@dataclass
class SplitPartition:
    category: str
    sheet_name: str
    is_valid_name: bool
    row_count: int
    reason: str = ""
    export_path: Optional[str] = None


def _check_options(options):
    if options.encoding not in SUPPORTED_ENCODINGS:
        raise ValueError(f"不支持的编码：{options.encoding}")
    if len(options.csv_delimiter) != 1:
        raise ValueError("CSV 分隔符必须是单个字符。")


def validate_sheet_name(name):
    """校验工作表名是否合法，返回 (是否合法, 说明)。"""
    text = str(name)
    if text.strip() == "":
        return False, "名称为空"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    bad = sorted(set(ch for ch in text if ch in INVALID_SHEET_CHARS))
    if bad:
        return False, "包含非法字符：" + "".join(bad)
    if text.startswith("'") or text.endswith("'"):
        return False, "不能以单引号开头或结尾"
    if text.lower() in RESERVED_SHEET_NAMES:
        return False, "与保留名称冲突"
    return True, "合法"


def sanitize_sheet_name(name, used) -> str:
    """将任意文本修正为合法工作表名，并保证与 used 中的名称不重复（不区分大小写）。"""
    text = str(name)
    for ch in INVALID_SHEET_CHARS:
        text = text.replace(ch, "_")
    text = text.strip().strip("'").strip()
    if not text:
        text = "Sheet"
    if text.lower() in RESERVED_SHEET_NAMES:
        text += "_"
    base = text[:MAX_SHEET_NAME_LENGTH]
    candidate = base
    index = 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def split_by_field(df, field) -> dict:
    """按字段取值拆分数据，返回 {取值文本: 子表}。缺失值归为“缺失值”组。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    labels = df[field].map(lambda v: MISSING_LABEL if pd.isna(v) else str(v))
    groups = {}
    for label in labels.unique():
        groups[label] = df.loc[labels == label].copy()
    return groups


def build_partitions(df, field) -> list:
    """生成拆分分区信息，包括工作表名校验与修正结果。"""
    groups = split_by_field(df, field)
    used = set()
    resolved = {}
    for category in groups:
        valid, reason = validate_sheet_name(category)
        if valid and category.lower() not in used:
            used.add(category.lower())
            resolved[category] = (category, True, "合法")
        else:
            resolved[category] = (None, False, reason if not valid else "与其他工作表名重复")
    for category in groups:
        sheet, valid, reason = resolved[category]
        if sheet is None:
            sheet = sanitize_sheet_name(category, used)
            resolved[category] = (sheet, valid, reason)
    partitions = []
    for category, sub in groups.items():
        sheet, valid, reason = resolved[category]
        partitions.append(SplitPartition(
            category=category,
            sheet_name=sheet,
            is_valid_name=valid,
            row_count=len(sub),
            reason=reason,
        ))
    return partitions


def _unique_file_name(text, used) -> str:
    base = INVALID_FILE_CHARS.sub("_", str(text)).strip().strip(".") or "文件"
    base = base[:100]
    candidate = base
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _apply_formatter(sub, options, formatter):
    if options.apply_formatting and formatter is not None:
        return formatter(sub)
    return sub


def export_split_excel(df, field, directory, options, formatter=None) -> list:
    """按字段拆分，每个取值输出一个独立 Excel 文件，工作表名使用合法化后的字段取值。"""
    _check_options(options)
    partitions = build_partitions(df, field)
    groups = split_by_field(df, field)
    os.makedirs(directory, exist_ok=True)
    used_files = set()
    for part in partitions:
        sub = _apply_formatter(groups[part.category], options, formatter)
        file_name = _unique_file_name(part.category, used_files) + ".xlsx"
        path = os.path.join(directory, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=part.sheet_name, index=False)
        part.export_path = path
    return partitions


def export_csv_batch(df, field, directory, options, formatter=None) -> list:
    """批量导出 CSV。field 为 None 时导出整个数据为一个文件。返回导出文件路径列表。"""
    _check_options(options)
    os.makedirs(directory, exist_ok=True)
    used_files = set()
    paths = []
    if field is None:
        sub = _apply_formatter(df, options, formatter)
        path = os.path.join(directory, _unique_file_name("export", used_files) + ".csv")
        sub.to_csv(path, index=False, sep=options.csv_delimiter, encoding=options.encoding)
        return [path]
    groups = split_by_field(df, field)
    for category, sub_df in groups.items():
        sub = _apply_formatter(sub_df, options, formatter)
        path = os.path.join(directory, _unique_file_name(category, used_files) + ".csv")
        sub.to_csv(path, index=False, sep=options.csv_delimiter, encoding=options.encoding)
        paths.append(path)
    return paths
