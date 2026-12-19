"""数据导入与元数据解析模块。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List

import pandas as pd

from data_processor import classify_field_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class DataFile:
    file_path: str
    file_name: str
    file_format: str
    imported_at: datetime


def open_excel_file(path: str) -> DataFile:
    """校验 Excel 文件路径与格式，返回 DataFile 信息。"""
    cleaned = path.strip().strip('"').strip("'")
    if cleaned == "":
        raise ValueError("文件路径不能为空")
    full_path = os.path.abspath(os.path.expanduser(cleaned))
    if not os.path.isfile(full_path):
        raise FileNotFoundError(f"文件不存在：{full_path}")
    ext = os.path.splitext(full_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return DataFile(
        file_path=full_path,
        file_name=os.path.basename(full_path),
        file_format=ext.lstrip("."),
        imported_at=datetime.now(),
    )


def list_worksheets(data_file: DataFile) -> List[str]:
    """自动识别工作表数量与名称。"""
    try:
        with pd.ExcelFile(data_file.file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库") from exc


def read_worksheets(data_file: DataFile, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定工作表（可批量），返回 {工作表名: DataFrame}。"""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            df = pd.read_excel(data_file.file_path, sheet_name=name)
        except ImportError as exc:
            raise RuntimeError("读取 .xls 文件需要安装 xlrd 库") from exc
        df.columns = [str(c).strip() for c in df.columns]
        df = df.dropna(how="all").reset_index(drop=True)
        result[name] = df
    return result


def worksheet_info(sheets: Dict[str, pd.DataFrame]) -> List[dict]:
    """工作表基本信息：名称、行数、列数。"""
    return [
        {"name": name, "rowCount": int(df.shape[0]), "columnCount": int(df.shape[1])}
        for name, df in sheets.items()
    ]


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段元数据：字段名、数据类型、非空数、缺失数、缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": classify_field_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失率": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows)


def preview_data(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    """数据预览：返回前 N 行。"""
    return df.head(rows)
