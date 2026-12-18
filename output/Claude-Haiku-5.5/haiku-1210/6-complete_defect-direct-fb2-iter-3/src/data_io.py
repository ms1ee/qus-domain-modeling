"""Excel import helpers: sheet listing, reading and preview."""

import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataImportError(Exception):
    """Raised when an Excel file cannot be imported."""


def validate_excel_path(path):
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """Return the worksheet names of an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            names = [str(n) for n in workbook.sheet_names]
    except ImportError as exc:
        raise DataImportError(f"缺少读取该文件所需的依赖库：{exc}")
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}")
    if not names:
        raise DataImportError("该文件不包含任何工作表。")
    return names


def read_sheets(path, sheet_names):
    """Read the given worksheets; returns {sheet_name: DataFrame}."""
    validate_excel_path(path)
    if not sheet_names:
        raise DataImportError("请至少选择一个工作表。")
    try:
        data = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise DataImportError(f"缺少读取该文件所需的依赖库：{exc}")
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}")

    result = {}
    for name in sheet_names:
        frame = data[name].dropna(how="all").reset_index(drop=True)
        result[name] = frame
    return result


def preview(df, n):
    """Return the first n rows of df."""
    if n < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
</antml>
