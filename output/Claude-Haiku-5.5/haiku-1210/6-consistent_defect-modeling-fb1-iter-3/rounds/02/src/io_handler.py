"""数据导入与导出模块：工作簿读取、工作表读取、CSV/Excel 导出、按字段拆分导出。"""
from __future__ import annotations

import codecs
import os
import re
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31


@dataclass
class Workbook:
    """工作簿信息。"""
    file_path: str
    file_format: str
    worksheet_count: int
    worksheet_names: List[str]


def validate_input_file(path: str) -> str:
    """校验输入文件路径与格式，返回绝对路径。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_worksheets(path: str) -> List[str]:
    """获取工作表名称列表。"""
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该文件缺少必要的解析库（.xls 格式需要 xlrd）。") from exc
    except Exception as exc:
        raise RuntimeError(f"无法读取Excel文件：{exc}") from exc


def open_workbook(path: str) -> Workbook:
    """打开工作簿，识别工作表数量与名称。"""
    abs_path = validate_input_file(path)
    names = list_worksheets(abs_path)
    if not names:
        raise ValueError("该文件中没有可用的工作表。")
    return Workbook(
        file_path=abs_path,
        file_format=os.path.splitext(abs_path)[1].lower().lstrip("."),
        worksheet_count=len(names),
        worksheet_names=names,
    )


def read_worksheet(path: str, sheet_name: str) -> pd.DataFrame:
    """读取单个工作表。"""
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise RuntimeError("读取该文件缺少必要的解析库（.xls 格式需要 xlrd）。") from exc
    except Exception as exc:
        raise RuntimeError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc


def read_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表。"""
    return {name: read_worksheet(path, name) for name in sheet_names}


def validate_encoding(encoding: str) -> str:
    """校验编码名称是否合法。"""
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")
    return encoding


def _unique_path(path: str) -> str:
    """若路径已存在则追加序号，返回不冲突的路径。"""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    index = 1
    while os.path.exists(f"{stem}_{index}{ext}"):
        index += 1
    return f"{stem}_{index}{ext}"


def export_csv(df: pd.DataFrame, path: str, delimiter: str, encoding: str) -> str:
    """导出单个 CSV 文件。"""
    validate_encoding(encoding)
    if not path:
        raise ValueError("输出路径不能为空。")
    if not path.lower().endswith(".csv"):
        path = f"{path}.csv"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return os.path.abspath(path)


def export_csv_batch(frames: Dict[str, pd.DataFrame], out_dir: str,
                     delimiter: str, encoding: str) -> List[str]:
    """批量导出多个数据集为 CSV 文件，每个数据集一个文件。"""
    validate_encoding(encoding)
    if not out_dir:
        raise ValueError("输出目录不能为空。")
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    used = set()
    for name, frame in frames.items():
        stem = sanitize_file_name(name)
        candidate = os.path.join(out_dir, f"{stem}.csv")
        index = 1
        while candidate.lower() in used or os.path.exists(candidate):
            candidate = os.path.join(out_dir, f"{stem}_{index}.csv")
            index += 1
        used.add(candidate.lower())
        frame.to_csv(candidate, sep=delimiter, index=False, encoding=encoding)
        paths.append(os.path.abspath(candidate))
    return paths


def export_excel_file(df: pd.DataFrame, path: str, sheet_name: str = "Sheet1") -> str:
    """导出单个 Excel 文件。"""
    if not path:
        raise ValueError("输出路径不能为空。")
    if not path.lower().endswith((".xlsx",)):
        path = f"{path}.xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    sheet = sanitize_sheet_name(sheet_name, set())
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet, index=False)
    return os.path.abspath(path)


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，忽略字段为空的记录。"""
    if field not in df.columns:
        raise KeyError(f"字段 '{field}' 不存在。")
    groups: Dict[str, pd.DataFrame] = {}
    valid = df.dropna(subset=[field])
    for value, group in valid.groupby(field, sort=False):
        groups[str(value)] = group.reset_index(drop=True)
    return groups


def sanitize_sheet_name(name: str, used: set) -> str:
    """将字段值转换为合法的 Excel 工作表名称（长度不超过31，不含非法字符，唯一）。"""
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'").strip()
    if not cleaned:
        cleaned = "Sheet"
    if cleaned.lower() == "history":
        cleaned = f"{cleaned}_"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    base = cleaned
    lowered = {u.lower() for u in used}
    index = 1
    while cleaned.lower() in lowered:
        suffix = f"_{index}"
        cleaned = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(cleaned)
    return cleaned


def sanitize_file_name(name: str) -> str:
    """将名称转换为合法的文件名。"""
    cleaned = INVALID_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return cleaned or "output"


def export_split_excel(groups: Dict[str, pd.DataFrame], out_dir: str, base_name: str) -> List[str]:
    """按拆分结果输出独立 Excel 文件，每个文件的工作表名称为合法化后的字段值。"""
    if not out_dir:
        raise ValueError("输出目录不能为空。")
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    used_sheet_names: set = set()
    for value, frame in groups.items():
        sheet_name = sanitize_sheet_name(value, used_sheet_names)
        file_stem = sanitize_file_name(f"{base_name}_{value}")
        path = _unique_path(os.path.join(out_dir, f"{file_stem}.xlsx"))
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
        paths.append(os.path.abspath(path))
    return paths
