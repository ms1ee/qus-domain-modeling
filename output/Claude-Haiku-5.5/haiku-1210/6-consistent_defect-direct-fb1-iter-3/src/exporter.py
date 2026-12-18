"""数据拆分与导出：按字段拆分、Excel 与 CSV 批量导出。"""

import codecs
import os

import pandas as pd

from .utils import INVALID_SHEET_CHARS, sanitize_filename

MAX_SHEET_NAME_LENGTH = 31


def sanitize_sheet_name(name, existing=None):
    """将任意取值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    existing = existing or []
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    base = base[:MAX_SHEET_NAME_LENGTH]
    taken = {e.lower() for e in existing}
    candidate = base
    idx = 1
    while candidate.lower() in taken:
        suffix = f"_{idx}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。缺失值记录不参与拆分。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, group in df.dropna(subset=[column]).groupby(column, sort=False):
        key = str(value)
        groups[key] = group.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值。")
    return groups


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def export_split_excel(groups, output_dir, formatter=None):
    """每个分组输出为一个独立 Excel 文件，工作表名使用合法化后的取值。"""
    _ensure_dir(output_dir)
    paths = []
    for name, group in groups.items():
        data = formatter(group) if formatter else group
        sheet = sanitize_sheet_name(name)
        path = os.path.join(output_dir, f"{sanitize_filename(name)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_excel_workbook(frames, path, formatter=None):
    """将多个数据表写入同一个 Excel 文件的不同工作表。"""
    directory = os.path.dirname(os.path.abspath(path))
    _ensure_dir(directory)
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in frames.items():
            data = formatter(df) if formatter else df
            sheet = sanitize_sheet_name(name, used)
            used.append(sheet)
            data.to_excel(writer, sheet_name=sheet, index=False)
    return path


def export_csv_batch(frames, output_dir, delimiter=",", encoding="utf-8-sig", formatter=None):
    """批量导出 CSV 文件，每个数据表一个文件。"""
    if delimiter == "":
        raise ValueError("CSV 分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的文件编码：{encoding}")
    _ensure_dir(output_dir)
    paths = []
    for name, df in frames.items():
        data = formatter(df) if formatter else df
        path = os.path.join(output_dir, f"{sanitize_filename(name)}.csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
