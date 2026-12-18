"""Excel import, worksheet discovery, metadata and preview."""

import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class ExcelImportError(Exception):
    """Raised when an Excel file cannot be imported."""


def normalize_path(raw):
    """Strip whitespace and surrounding quotes from a user-entered path."""
    text = (raw or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    return text


def validate_excel_path(path):
    """Validate an Excel file path and return its absolute form."""
    if not path:
        raise ExcelImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ExcelImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ExcelImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_worksheets(path):
    """Return the list of worksheet names in the workbook."""
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ExcelImportError("读取 .xls 文件需要 xlrd 库，当前环境不可用。") from exc
    except Exception as exc:
        raise ExcelImportError(f"无法读取 Excel 文件：{exc}") from exc


def read_worksheets(path, sheet_names):
    """Read the given worksheets; returns dict name -> DataFrame."""
    data = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                if name not in xls.sheet_names:
                    raise ExcelImportError(f"工作表不存在：{name}")
                data[name] = pd.read_excel(xls, sheet_name=name)
    except ExcelImportError:
        raise
    except ImportError as exc:
        raise ExcelImportError("读取 .xls 文件需要 xlrd 库，当前环境不可用。") from exc
    except Exception as exc:
        raise ExcelImportError(f"读取工作表失败：{exc}") from exc
    return data


def get_worksheet_info(name, df, selected):
    """Worksheet summary: name, rowCount, columnCount, selected."""
    return {
        "name": name,
        "rowCount": int(len(df)),
        "columnCount": int(len(df.columns)),
        "selected": bool(selected),
    }


def preview_data(df, rows=10):
    """Return the first `rows` rows of df."""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
