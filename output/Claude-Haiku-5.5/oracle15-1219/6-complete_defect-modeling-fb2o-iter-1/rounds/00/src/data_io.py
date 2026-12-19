"""Excel import, worksheet discovery and field metadata parsing."""
import datetime as _dt
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataImportError(Exception):
    """Raised when a data file cannot be imported."""


def is_numeric_series(series):
    """Return True for numeric (non-boolean) series."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def validate_file_path(path):
    if not path or not os.path.isfile(path):
        raise DataImportError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("不支持的文件格式，仅支持 .xlsx 或 .xls 文件。")


def list_worksheets(path):
    """Return the names of all worksheets in the Excel file."""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少必要的解析库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取 Excel 文件：{exc}") from exc


def read_worksheets(path, sheet_names):
    """Read the given worksheets; returns dict sheet_name -> DataFrame."""
    validate_file_path(path)
    result = {}
    try:
        with pd.ExcelFile(path) as xls:
            available = list(xls.sheet_names)
            for name in sheet_names:
                if name not in available:
                    raise DataImportError(f"工作表“{name}”不存在。")
                result[name] = pd.read_excel(xls, sheet_name=name)
    except DataImportError:
        raise
    except ImportError as exc:
        raise DataImportError("读取该文件缺少必要的解析库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return result


def infer_data_type(series):
    """Infer the data type of a column: 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "categorical"
    if all(isinstance(v, (_dt.datetime, _dt.date)) for v in values.head(200)):
        return "date"
    sample = values.astype(str).head(200)
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_field_metadata(df):
    """Return a list of dicts: name, dataType, missingRatio for each field."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        ratio = float(series.isna().mean()) if total else 0.0
        rows.append({
            "name": str(column),
            "dataType": infer_data_type(series),
            "missingRatio": ratio,
        })
    return rows


def worksheet_summary(name, df):
    """Return name, rowCount and columnCount of a worksheet."""
    return {"name": name, "rowCount": int(len(df)), "columnCount": int(len(df.columns))}


def preview_data(df, n):
    """Return the first n rows of the data."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
