"""Excel workbook import, sheet discovery, metadata parsing and data preview."""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10
DATE_SAMPLE_SIZE = 200
DATE_RATIO_THRESHOLD = 0.9
NUMERIC_RATIO_THRESHOLD = 0.95


class WorkbookError(Exception):
    """Raised when a workbook cannot be validated or read."""


def validate_file_path(path):
    """Validate that the path exists and has a supported extension; return absolute path."""
    if not path or not os.path.isfile(path):
        raise WorkbookError("文件不存在，请检查路径是否正确。")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise WorkbookError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheets(path):
    """Return the list of worksheet names in the workbook."""
    path = validate_file_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError:
        raise WorkbookError("读取 .xls 文件需要 xlrd 库，可将文件另存为 .xlsx 后再导入。")
    except Exception as exc:
        raise WorkbookError(f"无法读取工作簿：{exc}")


def load_sheet(path, sheet_name):
    """Load one worksheet into a DataFrame."""
    path = validate_file_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError:
        raise WorkbookError("读取 .xls 文件需要 xlrd 库，可将文件另存为 .xlsx 后再导入。")
    except Exception as exc:
        raise WorkbookError(f"读取工作表 '{sheet_name}' 失败：{exc}")


def load_sheets(path, sheet_names):
    """Batch import several worksheets; returns dict sheet name -> DataFrame."""
    return {name: load_sheet(path, name) for name in sheet_names}


def get_workbook_info(path):
    """Return workbook-level and worksheet-level metadata as a dict."""
    path = validate_file_path(path)
    names = list_sheets(path)
    sheets = []
    for index, name in enumerate(names, start=1):
        df = load_sheet(path, name)
        sheets.append({
            "index": index,
            "name": name,
            "rowCount": int(len(df)),
            "columnCount": int(df.shape[1]),
        })
    return {
        "filePath": path,
        "fileName": os.path.basename(path),
        "format": os.path.splitext(path)[1].lower().lstrip("."),
        "sheetCount": len(names),
        "sheets": sheets,
    }


def infer_data_type(series):
    """Infer field type: 'numerical', 'categorical' or 'date'."""
    if ptypes.is_bool_dtype(series):
        return "categorical"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    values = series.dropna()
    if values.empty:
        return "categorical"
    sample = values.astype(str).head(DATE_SAMPLE_SIZE)
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().mean() >= NUMERIC_RATIO_THRESHOLD:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_RATIO_THRESHOLD:
        return "date"
    return "categorical"


def field_metadata(df):
    """Return a list of dicts: name, dataType, missingValueRatio for each field."""
    total = len(df)
    result = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        ratio = missing / total if total else 0.0
        result.append({
            "name": str(column),
            "dataType": infer_data_type(df[column]),
            "missingValueRatio": float(ratio),
        })
    return result


def preview_data(df, rows=DEFAULT_PREVIEW_ROWS):
    """Return the first N rows of the data."""
    if rows <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
