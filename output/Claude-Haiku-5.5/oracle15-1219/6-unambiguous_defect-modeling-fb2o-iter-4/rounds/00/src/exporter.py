"""数据拆分与导出模块：按字段拆分、合法工作表名生成、Excel/CSV 导出。"""
import os
import re
from dataclasses import dataclass

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
MAX_SHEET_NAME_LENGTH = 31
EMPTY_LABEL = "空值"


@dataclass
class ExportFile:
    file_path: str
    format: str
    sheet_name: str


def legal_sheet_name(name, used=None):
    """将任意文本转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、避免重名）。"""
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not base:
        base = EMPTY_LABEL
    base = base[:MAX_SHEET_NAME_LENGTH]
    used_lower = {u.lower() for u in (used or [])}
    candidate = base
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def _raw_label(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return EMPTY_LABEL if pd.isna(value) else str(value)


def _safe_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_")
    return cleaned or "未命名"


def split_by_field(df, field):
    """按字段取值拆分数据，返回 {合法工作表名: 子DataFrame}。"""
    if field not in df.columns:
        raise ValueError(f"拆分字段 '{field}' 不存在。")
    groups = {}
    used = []
    for value, sub in df.groupby(field, dropna=False, sort=False):
        label = _raw_label(value)
        legal = legal_sheet_name(label, used)
        used.append(legal)
        groups[legal] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分结果为空，请检查数据。")
    return groups


def _ensure_dir(path):
    if path:
        os.makedirs(path, exist_ok=True)


def export_split_excel(groups, output_dir, base_name, apply_format=None):
    """每个分组导出为一个独立的 Excel 文件，工作表名为合法的字段取值。"""
    _ensure_dir(output_dir)
    files = []
    for sheet_name, sub in groups.items():
        sheet = legal_sheet_name(sheet_name)
        out_df = apply_format(sub) if apply_format else sub
        path = os.path.join(output_dir, f"{base_name}_{_safe_filename(sheet)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet, index=False)
        files.append(ExportFile(path, "xlsx", sheet))
    return [f.__dict__ for f in files]


def export_split_csv(groups, output_dir, base_name, sep=",", encoding="utf-8-sig", apply_format=None):
    """每个分组批量导出为独立的 CSV 文件。"""
    _ensure_dir(output_dir)
    files = []
    for sheet_name, sub in groups.items():
        out_df = apply_format(sub) if apply_format else sub
        path = os.path.join(output_dir, f"{base_name}_{_safe_filename(sheet_name)}.csv")
        out_df.to_csv(path, sep=sep, encoding=encoding, index=False)
        files.append(ExportFile(path, "csv", sheet_name))
    return [f.__dict__ for f in files]


def export_csv_file(df, path, sep=",", encoding="utf-8-sig"):
    """将单个 DataFrame 导出为 CSV 文件。"""
    _ensure_dir(os.path.dirname(os.path.abspath(path)))
    df.to_csv(path, sep=sep, encoding=encoding, index=False)
    return [ExportFile(path, "csv", os.path.basename(path)).__dict__]


def export_workbook(sheets, path, apply_format=None):
    """将多个工作表写入同一个 Excel 工作簿，工作表名使用合法名称。"""
    _ensure_dir(os.path.dirname(os.path.abspath(path)))
    used = []
    files = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            sheet = legal_sheet_name(name, used)
            used.append(sheet)
            out_df = apply_format(df) if apply_format else df
            out_df.to_excel(writer, sheet_name=sheet, index=False)
            files.append(ExportFile(path, "xlsx", sheet).__dict__)
    return files
