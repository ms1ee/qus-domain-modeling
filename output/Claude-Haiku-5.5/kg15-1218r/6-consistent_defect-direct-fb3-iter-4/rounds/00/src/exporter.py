"""数据拆分与导出模块。"""
import codecs
import os
import re

import pandas as pd

from analysis import is_numerical_field
from data_processor import apply_format_rules

ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_LEN = 31


def check_sheet_name(name):
    """检查名称是否可作为 Excel 工作表名，返回 (是否合法, 原因说明)。"""
    text = str(name)
    if text.strip() == "":
        return False, "名称为空"
    if ILLEGAL_SHEET_CHARS.search(text):
        return False, "包含非法字符 \\ / * ? : [ ]"
    if text.startswith("'") or text.endswith("'"):
        return False, "不能以单引号开头或结尾"
    if len(text) > MAX_SHEET_LEN:
        return False, f"长度超过 {MAX_SHEET_LEN} 个字符"
    return True, "合法"


def legal_sheet_name(name):
    """将字段值转换为合法的工作表名称。"""
    text = ILLEGAL_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_LEN].strip()
    return text or "Sheet"


def sanitize_filename(name):
    """将字符串转换为合法的文件名片段。"""
    text = re.sub(r'[\\/*?:"<>|\s]+', "_", str(name)).strip("._")
    return text[:100] or "data"


def split_by_field(df, field):
    """按分类字段的取值拆分数据，返回 {字段值: DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"字段 '{field}' 不存在。")
    if is_numerical_field(df[field]):
        raise ValueError("所选字段为数值型连续字段，请选择分类字段进行拆分。")
    groups = {}
    for value, sub in df.groupby(field, sort=False, dropna=True):
        groups[str(value)] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有有效取值，无法拆分。")
    return groups


def _unique_path(directory, filename, used):
    base, ext = os.path.splitext(filename)
    candidate = filename
    i = 1
    while candidate.lower() in used:
        candidate = f"{base}_{i}{ext}"
        i += 1
    used.add(candidate.lower())
    return os.path.join(directory, candidate)


def export_split_excel(groups, directory, base_name, rules=None):
    """将每个分组输出为独立的 Excel 文件，工作表名为合法的字段值。"""
    os.makedirs(directory, exist_ok=True)
    paths = []
    used = set()
    for value, sub in groups.items():
        data = apply_format_rules(sub, rules) if rules else sub
        sheet = legal_sheet_name(value)
        filename = f"{sanitize_filename(base_name)}_{sanitize_filename(value)}.xlsx"
        path = _unique_path(directory, filename, used)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码格式: {encoding}")
    return encoding


def export_csv_batch(groups, directory, base_name, delimiter=",", encoding="utf-8-sig", rules=None):
    """批量导出 CSV 文件，需指定分隔符与编码。"""
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    check_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    paths = []
    used = set()
    for value, sub in groups.items():
        data = apply_format_rules(sub, rules) if rules else sub
        filename = f"{sanitize_filename(base_name)}_{sanitize_filename(value)}.csv"
        path = _unique_path(directory, filename, used)
        data.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths
