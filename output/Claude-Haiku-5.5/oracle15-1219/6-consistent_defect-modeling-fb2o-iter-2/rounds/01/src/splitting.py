"""数据拆分与导出模块：按分类字段拆分、Excel/CSV 导出。"""

import codecs
import os
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .formatting import FormattingRule, apply_formatting_rule, value_key

EXCEL_SHEET_MAX_LEN = 31
EXPORT_FORMATS = ("xlsx", "csv")
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"无效的编码：{encoding}") from None
    return encoding


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按分类字段的取值拆分数据，空值归入 '空值' 分组。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    groups: Dict[str, pd.DataFrame] = {}
    for value, part in df.groupby(field, sort=False, dropna=False):
        label = "空值" if pd.isna(value) else value_key(value)
        key = label
        index = 1
        while key in groups:
            key = f"{label}_{index}"
            index += 1
        groups[key] = part.reset_index(drop=True)
    return groups


def sanitize_sheet_name(label: str, used: set) -> str:
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限长、避免重名）。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(label)).strip().strip("'")
    name = name[:EXCEL_SHEET_MAX_LEN] or "Sheet"
    lowered = {item.lower() for item in used}
    candidate = name
    index = 1
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:EXCEL_SHEET_MAX_LEN - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(label: str, used: set) -> str:
    """将字段值转换为合法的文件名（不含扩展名），避免重名。"""
    name = _INVALID_FILE_CHARS.sub("_", str(label)).strip() or "未命名"
    name = name[:100]
    lowered = {item.lower() for item in used}
    candidate = name
    index = 1
    while candidate.lower() in lowered:
        candidate = f"{name}_{index}"
        index += 1
    return candidate


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str,
                       rule: Optional[FormattingRule] = None) -> List[Tuple[str, str]]:
    """每个分组输出为一个独立的 Excel 文件，工作表名使用合法的字段值。"""
    os.makedirs(out_dir, exist_ok=True)
    results: List[Tuple[str, str]] = []
    used_files: set = set()
    for label, part in groups.items():
        data = apply_formatting_rule(part, rule) if rule is not None else part
        base = sanitize_file_name(label, used_files)
        used_files.add(base)
        sheet = sanitize_sheet_name(label, set())
        path = os.path.join(out_dir, base + ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        results.append((os.path.basename(path), sheet))
    return results


def export_split_csv(groups: Dict[str, pd.DataFrame], out_dir: str, delimiter: str,
                     encoding: str, rule: Optional[FormattingRule] = None) -> List[Tuple[str, None]]:
    """每个分组输出为一个 CSV 文件，需指定分隔符与编码。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    results: List[Tuple[str, None]] = []
    used_files: set = set()
    for label, part in groups.items():
        data = apply_formatting_rule(part, rule) if rule is not None else part
        base = sanitize_file_name(label, used_files)
        used_files.add(base)
        path = os.path.join(out_dir, base + ".csv")
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        results.append((os.path.basename(path), None))
    return results


def export_dataframe(df: pd.DataFrame, out_path: str, fmt: str,
                     delimiter: str = ",", encoding: str = "utf-8-sig") -> str:
    """将单个数据表导出为 xlsx 或 csv 文件，返回文件路径。"""
    if fmt not in EXPORT_FORMATS:
        raise ValueError("导出格式仅支持 xlsx 或 csv。")
    folder = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(folder, exist_ok=True)
    if fmt == "xlsx":
        df.to_excel(out_path, index=False, engine="openpyxl")
    else:
        if not delimiter:
            raise ValueError("分隔符不能为空。")
        validate_encoding(encoding)
        df.to_csv(out_path, index=False, sep=delimiter, encoding=encoding)
    return out_path
