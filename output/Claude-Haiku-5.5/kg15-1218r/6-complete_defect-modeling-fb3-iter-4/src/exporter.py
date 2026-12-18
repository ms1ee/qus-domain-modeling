"""数据拆分与 Excel 导出：按分类字段拆分、合法工作表名生成、可选格式化导出。"""
import os
import re

import pandas as pd
from openpyxl.utils import get_column_letter

import data_processor

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_LENGTH = 31


def sanitize_sheet_name(name, existing=()):
    """将字段取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_LENGTH]
    taken = {e.lower() for e in existing}
    candidate = text
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name):
    """将名称转换为合法的文件名。"""
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip(" .")
    return text[:100] or "文件"


def split_by_field(df, field):
    """按分类字段取值拆分数据，返回 {取值: DataFrame}，忽略缺失取值的记录。"""
    if field not in df.columns:
        raise ValueError(f"拆分字段 '{field}' 不存在。")
    valid = df[df[field].notna()]
    groups = {}
    for value, part in valid.groupby(field, sort=False):
        groups[str(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def write_excel(df, path, sheet_name, rule=None):
    """写入 Excel 文件，可选应用格式化规则，并自动调整列宽。"""
    work = data_processor.apply_formatting_rule(df, rule) if rule else df
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        work.to_excel(writer, sheet_name=sheet_name, index=False)
        ws = writer.sheets[sheet_name]
        for idx, col in enumerate(work.columns, 1):
            samples = [str(col)] + [str(v) for v in work[col].head(500).tolist()]
            width = min(max(max(len(s) for s in samples) + 2, 8), 60)
            ws.column_dimensions[get_column_letter(idx)].width = width
    return path


def export_split(df, field, output_dir, base_name, rule=None):
    """按分类字段拆分，每个取值输出一个独立 Excel 文件，工作表名使用合法取值。返回文件路径列表。"""
    groups = split_by_field(df, field)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used = set()
    for value, part in groups.items():
        base = sanitize_file_name(f"{base_name}_{value}" if base_name else value)
        file_name = f"{base}.xlsx"
        index = 1
        while file_name.lower() in used:
            file_name = f"{base}_{index}.xlsx"
            index += 1
        used.add(file_name.lower())
        sheet = sanitize_sheet_name(value)
        paths.append(write_excel(part, os.path.join(output_dir, file_name), sheet, rule))
    return paths


def export_dataframe(df, path, sheet_name, rule=None):
    """导出 DataFrame 到 Excel 文件，可选应用格式化规则。"""
    if not path.lower().endswith(".xlsx"):
        path = f"{path}.xlsx"
    return write_excel(df, path, sanitize_sheet_name(sheet_name), rule)
