"""Excel import, worksheet discovery and field metadata parsing."""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值"
TYPE_TEXT = "文本"
TYPE_DATE = "日期"

_DATE_SAMPLE_SIZE = 200
_DATE_THRESHOLD = 0.9


def validate_excel_path(path):
    """Check that the path points to an existing Excel file."""
    if not path or not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径是否正确")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return path


def list_sheet_names(path):
    """Return the list of worksheet names contained in the workbook."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError(f"缺少读取Excel所需的依赖库: {exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件: {exc}") from exc


def load_sheets(path, sheet_names=None):
    """Load one, several or all worksheets. Returns dict sheet_name -> DataFrame."""
    available = list_sheet_names(path)
    if sheet_names is None:
        sheet_names = available
    if not sheet_names:
        raise ValueError("未选择任何工作表")
    for name in sheet_names:
        if name not in available:
            raise ValueError(f"工作表 '{name}' 不存在")
    result = {}
    for name in sheet_names:
        result[name] = pd.read_excel(path, sheet_name=name)
    return result


def classify_column(series):
    """Classify a column as numerical, text or date (Chinese labels)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_bool_dtype(series):
        return TYPE_TEXT
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    values = series.dropna()
    if values.empty:
        return TYPE_TEXT
    sample = values.head(_DATE_SAMPLE_SIZE).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= _DATE_THRESHOLD:
        return TYPE_DATE
    return TYPE_TEXT


def build_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": classify_column(df[column]),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview_data(df, n=10):
    """Return the first n rows of the data."""
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
