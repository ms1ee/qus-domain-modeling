"""数据拆分与导出模块：Excel（多工作表/多文件）与CSV批量导出。"""
import codecs
import os
import re

import pandas as pd

import data_processor as dp

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:\*\?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def legal_sheet_name(value, used_names=()):
    """将字段值转换为合法的Excel工作表名（去除非法字符、限制31字符、去重）。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:MAX_SHEET_NAME_LENGTH]
    used_lower = {str(n).lower() for n in used_names}
    candidate = name
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def legal_file_name(value):
    """将任意文本转换为合法文件名。"""
    name = _INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return name or "unnamed"


def _validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def _ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def _unique_name(base, used):
    name = base
    index = 1
    while name.lower() in used:
        name = f"{base}_{index}"
        index += 1
    used.add(name.lower())
    return name


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: 子DataFrame}（忽略空值）。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for key, sub in df.groupby(column, sort=False):
        groups[str(key)] = sub.reset_index(drop=True)
    return groups


def _ensure_groups(groups):
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法导出")


def export_split_workbook(df, column, path, formatter=None):
    """按字段拆分，写入同一个Excel文件的多个工作表（工作表名为合法字段值）。"""
    groups = split_by_column(df, column)
    _ensure_groups(groups)
    _ensure_parent_dir(path)
    used = []
    summary = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for value, sub in groups.items():
            sheet = legal_sheet_name(value, used)
            used.append(sheet)
            out = formatter(sub) if formatter else sub
            out.to_excel(writer, sheet_name=sheet, index=False)
            summary.append({"取值": value, "工作表": sheet, "行数": len(out)})
    return summary


def export_split_files(df, column, out_dir, formatter=None):
    """按字段拆分，每个取值输出一个独立Excel文件（工作表名为合法字段值）。"""
    groups = split_by_column(df, column)
    _ensure_groups(groups)
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for value, sub in groups.items():
        file_stem = _unique_name(legal_file_name(value), used)
        path = os.path.join(out_dir, file_stem + ".xlsx")
        out = formatter(sub) if formatter else sub
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out.to_excel(writer, sheet_name=legal_sheet_name(value), index=False)
        paths.append(path)
    return paths


def export_split_csv(df, column, out_dir, encoding="utf-8-sig", sep=",", formatter=None):
    """按字段拆分，每个取值批量导出为一个CSV文件。"""
    _validate_encoding(encoding)
    groups = split_by_column(df, column)
    _ensure_groups(groups)
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for value, sub in groups.items():
        file_stem = _unique_name(legal_file_name(value), used)
        path = os.path.join(out_dir, file_stem + ".csv")
        out = formatter(sub) if formatter else sub
        out.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths


def export_datasets_csv(datasets, out_dir, encoding="utf-8-sig", sep=",", formatter=None):
    """批量导出多个数据集（如多个工作表）为CSV文件。"""
    _validate_encoding(encoding)
    if not datasets:
        raise ValueError("没有可导出的数据集")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for name, df in datasets.items():
        file_stem = _unique_name(legal_file_name(name), used)
        path = os.path.join(out_dir, file_stem + ".csv")
        out = formatter(df) if formatter else df
        out.to_csv(path, index=False, encoding=encoding, sep=sep)
        paths.append(path)
    return paths


def build_formatter(rules):
    """将导出格式化规则列表转换为单一的DataFrame变换函数；无规则时返回 None。"""
    if not rules:
        return None

    def _apply(frame):
        result = frame
        for rule in rules:
            result = dp.apply_format_rule(result, rule)
        return result

    return _apply
