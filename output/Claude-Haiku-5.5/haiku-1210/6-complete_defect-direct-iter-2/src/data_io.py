"""Excel import, sheet discovery, metadata parsing and preview helpers."""
import datetime as dt
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def check_file(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx/.xls 格式文件")


def list_sheet_names(path):
    """Return the list of worksheet names in an Excel file."""
    check_file(path)
    try:
        with pd.ExcelFile(path) as excel:
            return list(excel.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，可改用 .xlsx 文件") from exc


def read_sheets(path, sheet_names):
    """Read the given worksheets; returns dict sheet name -> DataFrame."""
    check_file(path)
    names = list(sheet_names)
    if not names:
        raise ValueError("未选择任何工作表")
    try:
        data = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，可改用 .xlsx 文件") from exc
    return dict(data)


def infer_column_type(series):
    """Return 'numerical', 'categorical' or 'date' for a column."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200)
    if not all(isinstance(v, (str, dt.date)) for v in sample):
        return "categorical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def build_metadata(df):
    """Return a DataFrame describing field names, types and missing values."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空记录数": total - missing,
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows)


def preview(df, n=5):
    """Return the first n rows of the DataFrame."""
    if n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
