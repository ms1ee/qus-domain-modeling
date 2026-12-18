"""数据拆分与导出模块：按字段拆分导出 Excel、批量导出 CSV。"""
import csv
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|\s]')
MAX_SHEET_NAME_LENGTH = 31
CSV_QUOTING = {
    "minimal": csv.QUOTE_MINIMAL,
    "all": csv.QUOTE_ALL,
    "nonnumeric": csv.QUOTE_NONNUMERIC,
    "none": csv.QUOTE_NONE,
}


def is_legal_sheet_name(name):
    """检查字符串是否可直接作为 Excel 工作表名。"""
    text = str(name)
    if not text.strip():
        return False
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(text):
        return False
    if text.startswith("'") or text.endswith("'"):
        return False
    return True


def sanitize_sheet_name(name, used=None):
    """将取值转换为合法工作表名；used 不为空时保证名称唯一（不区分大小写）。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:MAX_SHEET_NAME_LENGTH] or "Sheet"
    if used is None:
        return text
    used_lower = {u.lower() for u in used}
    candidate = text
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def split_by_field(df, field):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    groups = {}
    for value, sub in df.dropna(subset=[field]).groupby(field, sort=False):
        groups[str(value)] = sub.reset_index(drop=True)
    return groups


def _safe_file_base(text):
    base = INVALID_FILE_CHARS.sub("_", str(text)).strip("._") or "data"
    return base[:100]


def _unique_path(directory, base, ext):
    candidate = os.path.join(directory, f"{base}{ext}")
    index = 1
    while os.path.exists(candidate):
        candidate = os.path.join(directory, f"{base}_{index}{ext}")
        index += 1
    return candidate


def export_split_excel(df, field, output_dir, formatter=None):
    """
    按字段取值拆分，每个取值输出一个独立 Excel 文件，
    工作表名使用合法化后的取值。formatter 为可选的格式化函数。
    """
    os.makedirs(output_dir, exist_ok=True)
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("拆分字段没有有效取值")
    results = []
    for value, sub in groups.items():
        sheet = sanitize_sheet_name(value)
        output = formatter(sub) if formatter else sub
        path = _unique_path(output_dir, _safe_file_base(value), ".xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            output.to_excel(writer, sheet_name=sheet, index=False)
        results.append({
            "fileName": path,
            "format": "xlsx",
            "sheetName": sheet,
            "originalValue": value,
        })
    return results


def export_csv_files(frames, output_dir, sep=",", encoding="utf-8-sig", quoting="minimal"):
    """批量导出 CSV 文件，frames 为 {名称: DataFrame}。"""
    if quoting not in CSV_QUOTING:
        raise ValueError(f"不支持的引号模式：{quoting}")
    os.makedirs(output_dir, exist_ok=True)
    results = []
    for name, frame in frames.items():
        path = _unique_path(output_dir, _safe_file_base(name), ".csv")
        frame.to_csv(
            path,
            index=False,
            sep=sep,
            encoding=encoding,
            quoting=CSV_QUOTING[quoting],
            escapechar="\\" if quoting == "none" else None,
        )
        results.append({"fileName": path, "format": "csv", "sheetName": ""})
    return results


def export_excel_file(df, output_dir, file_base, sheet_name="Sheet1"):
    """将 DataFrame 导出为单个 Excel 文件，返回文件路径。"""
    os.makedirs(output_dir, exist_ok=True)
    sheet = sanitize_sheet_name(sheet_name)
    path = _unique_path(output_dir, _safe_file_base(file_base), ".xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet, index=False)
    return path
