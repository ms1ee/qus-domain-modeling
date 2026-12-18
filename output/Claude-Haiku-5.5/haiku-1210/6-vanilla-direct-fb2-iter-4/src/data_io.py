"""Excel import, sheet discovery, metadata parsing and data preview."""

import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(raw_path):
    """Validate a user supplied Excel path and return its absolute form."""
    if raw_path is None or not str(raw_path).strip():
        raise ValueError("文件路径不能为空")
    path = str(raw_path).strip().strip('"').strip("'")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    return os.path.abspath(path)


def get_sheet_names(path):
    """Return the list of worksheet names contained in the Excel file."""
    with pd.ExcelFile(path) as workbook:
        return list(workbook.sheet_names)


def read_sheet(path, sheet_name):
    """Read a single worksheet into a DataFrame."""
    return pd.read_excel(path, sheet_name=sheet_name)


def read_sheets(path, sheet_names):
    """Read several worksheets; returns dict {sheet_name: DataFrame} in given order."""
    result = {}
    with pd.ExcelFile(path) as workbook:
        for name in sheet_names:
            result[name] = pd.read_excel(workbook, sheet_name=name)
    return result


def infer_column_type(series):
    """Return the data type label of a column: 数值型 / 分类型 / 日期型."""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    return "分类型"


def get_metadata(df):
    """Metadata table: field name, data type, non-null count, missing count and missing ratio."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio:.2f}%",
        })
    return pd.DataFrame(rows)


def preview(df, n=10):
    """Return the first n rows of df."""
    return df.head(int(n))
