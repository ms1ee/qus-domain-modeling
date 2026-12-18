"""数据拆分与导出模块：按分类字段拆分、合法工作表名生成、独立Excel/CSV导出。"""

import codecs
import os
import re
from dataclasses import dataclass

import pandas as pd

EXCEL_SHEET_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")
FILE_NAME_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
EXCEL_MAX_SHEET_LENGTH = 31
MISSING_GROUP_LABEL = "缺失值"
RESERVED_SHEET_NAMES = {"history"}


@dataclass
class ExportConfig:
    """导出配置。"""
    format: str = "xlsx"
    delimiter: str = ","
    encoding: str = "utf-8-sig"
    apply_formatting: bool = False


def _normalize_path(path):
    return str(path).strip().strip('"').strip("'")


def _validate_csv_options(delimiter, encoding):
    if not delimiter or len(delimiter) != 1:
        raise ValueError("CSV分隔符必须为单个字符（如逗号、分号或制表符）。")
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def _prepare_output_dir(output_dir):
    if not output_dir or not str(output_dir).strip():
        raise ValueError("输出目录不能为空。")
    path = os.path.abspath(_normalize_path(output_dir))
    os.makedirs(path, exist_ok=True)
    return path


def split_by_field(df, field):
    """按分类字段取值拆分数据集，返回 {字段值字符串: DataFrame}。缺失值归入“缺失值”分组。"""
    if field not in df.columns:
        raise ValueError(f"字段不存在：{field}")
    parts = {}
    for value, part in df.groupby(field, sort=False, dropna=False):
        key = MISSING_GROUP_LABEL if pd.isna(value) else str(value)
        parts.setdefault(key, []).append(part)
    return {key: pd.concat(frames).reset_index(drop=True) for key, frames in parts.items()}


def sanitize_sheet_name(name, used=None):
    """将字段值转换为合法的Excel工作表名：去除非法字符、限制31字符、避免重名。"""
    used_names = {str(u).lower() for u in (used or [])}
    base = EXCEL_SHEET_FORBIDDEN.sub("_", str(name)).strip().strip("'")
    if not base:
        base = "Sheet"
    base = base[:EXCEL_MAX_SHEET_LENGTH]
    candidate = base
    index = 1
    while candidate.lower() in used_names or candidate.lower() in RESERVED_SHEET_NAMES:
        suffix = f"_{index}"
        candidate = base[:EXCEL_MAX_SHEET_LENGTH - len(suffix)] + suffix
        index += 1
    return candidate


def sanitize_file_name(name):
    """将名称转换为合法的文件名。"""
    base = FILE_NAME_FORBIDDEN.sub("_", str(name)).strip().rstrip(".")
    return (base or "untitled")[:100]


def _unique_file(output_dir, base, extension, used_files):
    name = base
    index = 1
    while f"{name}{extension}".lower() in used_files:
        name = f"{base}_{index}"
        index += 1
    file_name = f"{name}{extension}"
    used_files.add(file_name.lower())
    return os.path.join(output_dir, file_name), file_name


def export_split_to_excel(groups, output_dir, formatter=None):
    """将拆分结果逐组导出为独立Excel文件，工作表名使用合法的字段值。

    formatter: 可选的 DataFrame -> DataFrame 函数（用于应用格式化规则）。
    返回 [{fileName, sheetName, path, rowCount}, ...]。
    """
    out_dir = _prepare_output_dir(output_dir)
    results = []
    used_files = set()
    for key, part in groups.items():
        data = formatter(part) if formatter else part
        path, file_name = _unique_file(out_dir, sanitize_file_name(key), ".xlsx", used_files)
        sheet = sanitize_sheet_name(key)
        data.to_excel(path, sheet_name=sheet, index=False)
        results.append({
            "fileName": file_name,
            "sheetName": sheet,
            "path": path,
            "rowCount": len(data),
        })
    return results


def export_split_to_csv(groups, output_dir, delimiter=",", encoding="utf-8-sig", formatter=None):
    """批量导出为CSV文件（每组一个文件），需指定分隔符与编码。返回 [{fileName, path, rowCount}, ...]。"""
    _validate_csv_options(delimiter, encoding)
    out_dir = _prepare_output_dir(output_dir)
    results = []
    used_files = set()
    for key, part in groups.items():
        data = formatter(part) if formatter else part
        path, file_name = _unique_file(out_dir, sanitize_file_name(key), ".csv", used_files)
        data.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        results.append({"fileName": file_name, "path": path, "rowCount": len(data)})
    return results


def save_dataframe(df, output_path, delimiter=",", encoding="utf-8-sig"):
    """将单个 DataFrame 保存为 .xlsx 或 .csv 文件，返回保存的绝对路径。"""
    path = os.path.abspath(_normalize_path(output_path))
    ext = os.path.splitext(path)[1].lower()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    if ext == ".csv":
        _validate_csv_options(delimiter, encoding)
        df.to_csv(path, index=False, sep=delimiter, encoding=encoding)
    elif ext == ".xlsx":
        df.to_excel(path, index=False)
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 文件。")
    return path
