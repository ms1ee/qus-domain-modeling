"""数据拆分与导出模块：按字段拆分、Excel/CSV 导出、结果保存与加载。"""
import os
import re
from dataclasses import dataclass

import pandas as pd

from src.data_processor import apply_formatting_rule

EXCEL_SHEET_MAX_LEN = 31


@dataclass
class ExportFile:
    """对应领域模型 ExportFile。"""
    file_path: str
    sheet_name: str


def sanitize_sheet_name(name):
    """将字段值转换为合法的 Excel 工作表名：去除非法字符、限制长度、非空。"""
    text = re.sub(r"[\\/*?:\[\]]", "_", str(name)).strip()
    text = text.strip("'")
    if not text:
        text = "Sheet"
    return text[:EXCEL_SHEET_MAX_LEN]


def sanitize_file_name(name):
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip()
    if not text:
        text = "unnamed"
    return text[:100]


def _unique_path(directory, base_name, ext, used):
    candidate = base_name
    i = 1
    while f"{candidate}{ext}".lower() in used:
        candidate = f"{base_name}_{i}"
        i += 1
    used.add(f"{candidate}{ext}".lower())
    return os.path.join(directory, f"{candidate}{ext}")


def split_by_field(df, split_field):
    """按分类字段的取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if split_field not in df.columns:
        raise ValueError(f"拆分字段 '{split_field}' 不存在。")
    result = {}
    for value in df[split_field].dropna().unique():
        key = str(value)
        result[key] = df[df[split_field] == value].reset_index(drop=True)
    if not result:
        raise ValueError(f"字段 '{split_field}' 没有有效取值可供拆分。")
    return result


def export_split_excel(df, split_field, output_dir, rule=None):
    """按字段值拆分，每个取值输出一个独立 Excel 文件，工作表名使用合法的字段值。"""
    groups = split_by_field(df, split_field)
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    exported = []
    for value, sub in groups.items():
        sheet = sanitize_sheet_name(value)
        path = _unique_path(output_dir, sanitize_file_name(value), ".xlsx", used)
        data = apply_formatting_rule(sub, rule) if rule else sub
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        exported.append(ExportFile(file_path=os.path.abspath(path), sheet_name=sheet))
    return exported


def export_excel(df, file_path, sheet_name="Sheet1"):
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sanitize_sheet_name(sheet_name), index=False)
    return os.path.abspath(file_path)


def export_csv_batch(frames, output_dir, delimiter=",", encoding="utf-8-sig", rule=None):
    """批量导出 CSV。frames: {名称: DataFrame}，返回导出文件路径列表。"""
    if not frames:
        raise ValueError("没有可导出的数据。")
    os.makedirs(output_dir, exist_ok=True)
    used = set()
    paths = []
    for name, data in frames.items():
        path = _unique_path(output_dir, sanitize_file_name(name), ".csv", used)
        out = apply_formatting_rule(data, rule) if rule else data
        out.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(os.path.abspath(path))
    return paths


def save_dataframe(df, file_path):
    """按扩展名保存结果为 .xlsx 或 .csv。"""
    ext = os.path.splitext(file_path)[1].lower()
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".xlsx":
        df.to_excel(file_path, index=False, engine="openpyxl")
    elif ext == ".csv":
        df.to_csv(file_path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("结果文件仅支持 .xlsx 或 .csv 格式。")
    return os.path.abspath(file_path)


def load_dataframe(file_path):
    """加载 .xlsx 或 .csv 结果文件。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".xlsx":
        return pd.read_excel(file_path, engine="openpyxl")
    if ext == ".csv":
        return pd.read_csv(file_path, encoding="utf-8-sig")
    raise ValueError("仅支持加载 .xlsx 或 .csv 格式的结果文件。")
