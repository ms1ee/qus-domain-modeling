"""Excel import helpers: sheet discovery, reading, batch merging and preview."""

import os

import pandas as pd


SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
XLS_MESSAGE = "读取 .xls 文件需要 xlrd 库（本程序仅依赖 pandas/numpy/openpyxl），请将文件另存为 .xlsx 后重试"


def _engine(path):
    return "openpyxl" if os.path.splitext(path)[1].lower() == ".xlsx" else None


def list_sheets(path):
    """Return the names of all worksheets in an Excel file."""
    try:
        with pd.ExcelFile(path, engine=_engine(path)) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError(XLS_MESSAGE) from exc


def read_sheet(path, sheet_name):
    """Read a single worksheet."""
    try:
        return pd.read_excel(path, sheet_name=sheet_name, engine=_engine(path))
    except ImportError as exc:
        raise RuntimeError(XLS_MESSAGE) from exc


def read_sheets(path, sheet_names):
    """Read several worksheets, returning a dict {sheet_name: DataFrame}."""
    result = {}
    try:
        with pd.ExcelFile(path, engine=_engine(path)) as workbook:
            for name in sheet_names:
                result[name] = workbook.parse(name)
    except ImportError as exc:
        raise RuntimeError(XLS_MESSAGE) from exc
    return result


def combine_sheets(sheets):
    """Merge worksheet DataFrames, adding a 来源工作表 column that records the source sheet."""
    frames = []
    for name, df in sheets.items():
        part = df.copy()
        part.insert(0, "来源工作表", str(name))
        frames.append(part)
    if not frames:
        raise ValueError("没有可合并的工作表")
    return pd.concat(frames, ignore_index=True, sort=False)


def preview(df, n):
    """Return the first n rows of df."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
