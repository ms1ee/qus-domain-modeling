"""Excel data import, worksheet discovery, metadata parsing and preview."""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATA_TYPE_NUMERIC = "数值型"
DATA_TYPE_CATEGORICAL = "分类型"
DATA_TYPE_DATE = "日期型"
CONVERSION_THRESHOLD = 0.9


class DataLoadError(Exception):
    """Raised when a workbook or worksheet cannot be loaded."""


def validate_excel_path(file_path):
    """Check that the path points to an existing .xlsx/.xls file."""
    if not file_path:
        raise DataLoadError("文件路径不能为空。")
    if not os.path.isfile(file_path):
        raise DataLoadError(f"文件不存在：{file_path}")
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件。")
    return file_path


def list_sheets(file_path):
    """Return the list of worksheet names contained in the workbook."""
    validate_excel_path(file_path)
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataLoadError(f"缺少读取该文件所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取文件：{exc}") from exc


def read_sheet(file_path, sheet_name):
    """Read a single worksheet into a DataFrame."""
    validate_excel_path(file_path)
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataLoadError(f"缺少读取该文件所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取工作表“{sheet_name}”：{exc}") from exc


def read_sheets(file_path, sheet_names):
    """Batch-import several worksheets. Returns a dict sheet_name -> DataFrame."""
    if not sheet_names:
        raise DataLoadError("请至少选择一个工作表。")
    return {name: read_sheet(file_path, name) for name in sheet_names}


def _is_mostly_convertible(values, converter):
    """True when at least CONVERSION_THRESHOLD of the values convert successfully."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            converted = converter(values)
    except Exception:
        return False
    return float(converted.notna().mean()) >= CONVERSION_THRESHOLD


def infer_data_type(series):
    """Classify a column as 数值型, 日期型 or 分类型."""
    non_null = series.dropna()
    if non_null.empty:
        return DATA_TYPE_CATEGORICAL
    if pd.api.types.is_bool_dtype(series):
        return DATA_TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return DATA_TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    if _is_mostly_convertible(non_null, lambda v: pd.to_numeric(v, errors="coerce")):
        return DATA_TYPE_NUMERIC
    if _is_mostly_convertible(non_null, lambda v: pd.to_datetime(v, errors="coerce")):
        return DATA_TYPE_DATE
    return DATA_TYPE_CATEGORICAL


def get_metadata(df):
    """Return a DataFrame describing each field: name, data type, missing ratio."""
    rows = []
    for column in df.columns:
        series = df[column]
        missing_ratio = float(series.isna().mean()) if len(series) else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": infer_data_type(series),
            "缺失比例": missing_ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview_data(df, rows):
    """Return the first `rows` rows of the DataFrame."""
    if not isinstance(rows, int) or rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
