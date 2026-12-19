"""数据拆分与导出模块：按字段拆分、合法工作表名生成、Excel/CSV 批量导出。"""
import os
import re
from dataclasses import dataclass

import pandas as pd

from data_processor import apply_formatting_rule

MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 80
_SHEET_INVALID = re.compile(r"[\\/*?:\[\]]")
_FILE_INVALID = re.compile(r'[\\/:*?"<>|]')


@dataclass
class SplitOperation:
    split_value: str
    record_count: int


@dataclass
class ExportFile:
    file_path: str
    format: str
    sheet_name: str


def unique_name(candidate, used, max_length):
    """生成不与已用名称冲突（不区分大小写）且不超过长度限制的名称。"""
    base = candidate[:max_length]
    name = base
    index = 1
    lowered = {n.lower() for n in used}
    while name.lower() in lowered:
        suffix = f"_{index}"
        name = base[:max_length - len(suffix)] + suffix
        index += 1
    used.add(name)
    return name


def sanitize_sheet_name(value, used):
    """将字段取值转换为合法的 Excel 工作表名（去除非法字符、限制31字符、去重）。"""
    cleaned = _SHEET_INVALID.sub("_", str(value)).strip().strip("'")
    cleaned = cleaned or "Sheet"
    return unique_name(cleaned, used, MAX_SHEET_NAME_LENGTH)


def sanitize_file_name(value):
    cleaned = _FILE_INVALID.sub("_", str(value)).strip() or "未命名"
    return cleaned[:MAX_FILE_NAME_LENGTH]


def split_by_field(df, field):
    """按分类字段取值拆分数据集，返回 {取值字符串: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    keys = df[field].apply(
        lambda v: "(空值)" if pd.isna(v) else (str(v).strip() or "(空白)"))
    groups = {}
    for key, sub in df.groupby(keys, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def _prepare(df, rule, mapping):
    if rule is None:
        return df.copy()
    return apply_formatting_rule(df, rule, mapping)


def export_split_excel(groups, output_dir, base_name, rule=None, mapping=None,
                       single_workbook=False):
    """导出为 Excel：单工作簿多工作表（single_workbook=True），或每个取值一个独立文件。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    exports = []
    used_sheets = set()
    used_files = set()
    safe_base = sanitize_file_name(base_name)

    if single_workbook:
        file_name = unique_name(safe_base, used_files, MAX_FILE_NAME_LENGTH) + ".xlsx"
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for key, sub in groups.items():
                sheet = sanitize_sheet_name(key, used_sheets)
                _prepare(sub, rule, mapping).to_excel(writer, sheet_name=sheet, index=False)
                exports.append(ExportFile(path, "xlsx", sheet))
        return exports

    for key, sub in groups.items():
        sheet = sanitize_sheet_name(key, used_sheets)
        stem = unique_name(f"{safe_base}_{sanitize_file_name(key)}", used_files,
                           MAX_FILE_NAME_LENGTH)
        path = os.path.join(output_dir, f"{stem}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            _prepare(sub, rule, mapping).to_excel(writer, sheet_name=sheet, index=False)
        exports.append(ExportFile(path, "xlsx", sheet))
    return exports


def export_split_csv(groups, output_dir, base_name, rule=None, mapping=None,
                     encoding="utf-8-sig", sep=","):
    """批量导出为 CSV 文件，每个取值一个文件。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    exports = []
    used_files = set()
    safe_base = sanitize_file_name(base_name)
    for key, sub in groups.items():
        stem = unique_name(f"{safe_base}_{sanitize_file_name(key)}", used_files,
                           MAX_FILE_NAME_LENGTH)
        path = os.path.join(output_dir, f"{stem}.csv")
        _prepare(sub, rule, mapping).to_csv(path, index=False, encoding=encoding, sep=sep)
        exports.append(ExportFile(path, "csv", ""))
    return exports
