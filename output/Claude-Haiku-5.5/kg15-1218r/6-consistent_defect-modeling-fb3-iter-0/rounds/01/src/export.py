"""数据拆分与导出：按字段拆分、工作表名合法性校验、Excel 与 CSV 批量导出。"""

import codecs
import os
import re
from datetime import datetime

import pandas as pd

from .utils import InputError, ensure_dir

SHEET_NAME_MAX_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")


def is_legal_sheet_name(name):
    """检查字符串是否可作为 Excel 工作表名。"""
    if not isinstance(name, str) or not name.strip():
        return False
    if len(name) > SHEET_NAME_MAX_LENGTH:
        return False
    if _ILLEGAL_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return True


def make_sheet_name(value, used_names):
    """将拆分取值转换为合法且唯一的工作表名，并登记到 used_names 中。"""
    cleaned = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    cleaned = cleaned[:SHEET_NAME_MAX_LENGTH] or "Sheet"
    candidate = cleaned
    counter = 1
    while candidate.lower() in {name.lower() for name in used_names}:
        suffix = f"_{counter}"
        candidate = cleaned[:SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        counter += 1
    used_names.add(candidate)
    return candidate


def safe_file_stem(text, max_length=50):
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text)).strip("_.")
    return stem[:max_length] or "result"


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise InputError(f"不支持的编码：{encoding}") from exc


def split_by_field(df, field_name):
    """按分类字段取值拆分数据集，返回 {取值: DataFrame}。"""
    if field_name not in df.columns:
        raise InputError(f"字段不存在：{field_name}")
    valid = df.dropna(subset=[field_name])
    parts = {}
    for value, group in valid.groupby(field_name, sort=False):
        if group.empty:
            continue
        parts[str(value)] = group.reset_index(drop=True)
    if not parts:
        raise InputError("拆分字段没有有效取值")
    return parts


def export_excel(df, path, sheet_name="Sheet1"):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split_excel(parts, output_dir, base_name):
    """每个拆分取值输出一个独立 Excel 文件，工作表名使用合法化后的取值。"""
    ensure_dir(output_dir)
    paths = []
    used_sheets = set()
    for index, (value, part) in enumerate(parts.items(), 1):
        sheet = make_sheet_name(value, used_sheets)
        filename = f"{safe_file_stem(base_name)}_{index:03d}_{safe_file_stem(value, 30)}.xlsx"
        path = os.path.join(output_dir, filename)
        export_excel(part, path, sheet)
        paths.append(path)
    return paths


def export_split_csv(parts, output_dir, base_name, delimiter, encoding):
    """批量导出 CSV，需指定分隔符与编码。"""
    validate_encoding(encoding)
    ensure_dir(output_dir)
    paths = []
    for index, (value, part) in enumerate(parts.items(), 1):
        filename = f"{safe_file_stem(base_name)}_{index:03d}_{safe_file_stem(value, 30)}.csv"
        path = os.path.join(output_dir, filename)
        part.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def save_result_file(df, output_dir, name):
    """将结果保存为带时间戳的 Excel 文件，返回文件路径。"""
    stem = safe_file_stem(name)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"{stem}_{timestamp}.xlsx")
    return export_excel(df, path, make_sheet_name(stem, set()))
