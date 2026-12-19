"""Excel reading utilities."""
import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def check_excel_path(path):
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件。")
    return path


def _engine_for(path):
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_worksheets(path):
    """Return the list of worksheet names in the workbook."""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式") from exc
    if not names:
        raise ValueError("该文件不包含任何工作表")
    return names


def read_worksheets(path, names):
    """Read the given worksheets. Returns dict name -> DataFrame."""
    check_excel_path(path)
    sheets = {}
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            for name in names:
                df = workbook.parse(sheet_name=name)
                df.columns = [str(c).strip() for c in df.columns]
                sheets[name] = df
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式") from exc
    return sheets
