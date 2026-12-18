"""Excel 文件读取与工作表管理模块。"""
from __future__ import annotations

import os
from typing import Any, Dict, List

import pandas as pd

SUPPORTED_FORMATS = {".xlsx": "xlsx", ".xls": "xls"}


def _xls_error_message() -> str:
    return "读取 .xls 文件需要额外的 xlrd 库，当前环境不可用，请转换为 .xlsx 格式后再导入"


def validate_excel_path(path: str) -> str:
    """校验 Excel 文件路径，返回格式标识（xlsx / xls）。"""
    if not path:
        raise ValueError("文件路径不能为空")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_FORMATS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return SUPPORTED_FORMATS[ext]


def list_worksheets(path: str) -> List[str]:
    """返回文件中所有工作表名称。"""
    fmt = validate_excel_path(path)
    if fmt == "xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return list(workbook.sheetnames)
        finally:
            workbook.close()
    try:
        xls = pd.ExcelFile(path)
        names = list(xls.sheet_names)
        xls.close()
        return names
    except ImportError as exc:
        raise ValueError(_xls_error_message()) from exc


def read_worksheet(path: str, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表为 DataFrame，列名统一转换为字符串。"""
    validate_excel_path(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError(_xls_error_message()) from exc
    df.columns = [str(c) for c in df.columns]
    return df


def read_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表。"""
    return {name: read_worksheet(path, name) for name in sheet_names}


def describe_excel_file(path: str) -> Dict[str, Any]:
    """返回 ExcelFile 信息：filePath、format、worksheetCount。"""
    fmt = validate_excel_path(path)
    sheets = list_worksheets(path)
    return {
        "filePath": os.path.abspath(path),
        "format": fmt,
        "worksheetCount": len(sheets),
    }


def worksheet_info(name: str, df: pd.DataFrame, selected: bool = False) -> Dict[str, Any]:
    """返回工作表信息：name、rowCount、columnCount、isSelected。"""
    return {
        "name": name,
        "rowCount": int(df.shape[0]),
        "columnCount": int(df.shape[1]),
        "isSelected": bool(selected),
    }


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """数据预览：返回前 N 行。"""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
