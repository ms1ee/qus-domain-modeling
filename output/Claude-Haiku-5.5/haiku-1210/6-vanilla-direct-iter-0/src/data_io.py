"""Excel import, sheet discovery, metadata parsing and data preview."""

import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.8
NUMERIC_LIKE_THRESHOLD = 0.5
DEFAULT_PREVIEW_ROWS = 10


class DataImportError(Exception):
    """Raised when an Excel file cannot be imported."""


def validate_excel_path(path):
    """Validate that the path points to an existing .xlsx/.xls file and return the cleaned path."""
    if not isinstance(path, str) or not path.strip():
        raise DataImportError("文件路径不能为空。")
    cleaned = path.strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise DataImportError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return cleaned


def list_sheets(path):
    """Return the list of worksheet names contained in an Excel file."""
    path = validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise DataImportError(f"缺少读取依赖库（.xls 文件需要 xlrd）：{exc}") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc
    if not names:
        raise DataImportError("文件中没有工作表。")
    return names


def _read_sheet(path, sheet_name):
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataImportError(f"缺少读取依赖库（.xls 文件需要 xlrd）：{exc}") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表“{sheet_name}”失败：{exc}") from exc


def load_sheet(path, sheet_name):
    """Load a single worksheet into a DataFrame."""
    path = validate_excel_path(path)
    return _read_sheet(path, sheet_name)


def load_sheets(path, sheet_names):
    """Load several worksheets. Returns an ordered dict {sheet_name: DataFrame}."""
    path = validate_excel_path(path)
    if not sheet_names:
        raise DataImportError("请至少选择一个工作表。")
    result = {}
    for name in sheet_names:
        result[name] = _read_sheet(path, name)
    return result


def _try_parse_dates(non_null):
    strings = non_null.astype(str).str.strip()
    numeric_like = pd.to_numeric(strings, errors="coerce").notna().mean()
    if numeric_like >= NUMERIC_LIKE_THRESHOLD:
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(strings, errors="coerce")
    return parsed.notna().mean() >= DATE_PARSE_THRESHOLD


def infer_column_type(series):
    """Classify a column as 'numerical', 'categorical' or 'date'."""
    if ptypes.is_bool_dtype(series):
        return "categorical"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if ptypes.is_object_dtype(series) or ptypes.is_string_dtype(series):
        if _try_parse_dates(non_null):
            return "date"
    return "categorical"


def get_metadata(df):
    """Return a DataFrame describing each field: name, dtype, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "field": str(col),
            "dtype": str(series.dtype),
            "type": infer_column_type(series),
            "missing_count": missing,
            "missing_ratio": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(
        rows, columns=["field", "dtype", "type", "missing_count", "missing_ratio"]
    )


def preview(df, n=DEFAULT_PREVIEW_ROWS):
    """Return the first n rows of df."""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
