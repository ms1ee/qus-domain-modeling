"""Excel/CSV import, metadata parsing, preview and table persistence."""
import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

EXCEL_EXTENSIONS = (".xlsx", ".xls")
TABLE_EXTENSIONS = (".xlsx", ".xls", ".csv")


def _check_file(path, extensions):
    if not path or not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in extensions:
        raise ValueError("仅支持 " + "、".join(extensions) + " 格式文件。")
    return ext


def list_sheet_names(path):
    """Return the list of worksheet names of an Excel file."""
    _check_file(path, EXCEL_EXTENSIONS)
    try:
        xls = pd.ExcelFile(path)
    except ImportError as exc:
        raise ValueError(f"读取Excel所需依赖缺失：{exc}") from exc
    try:
        return list(xls.sheet_names)
    finally:
        xls.close()


def read_sheets(path, sheet_names):
    """Read the given worksheets. Returns a dict sheet name -> DataFrame."""
    _check_file(path, EXCEL_EXTENSIONS)
    names = list(sheet_names)
    try:
        raw = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ValueError(f"读取Excel所需依赖缺失（.xls 需要 xlrd）：{exc}") from exc
    frames = {}
    for name in names:
        df = raw[name].dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
        frames[name] = df
    return frames


def load_table(path):
    """Load a CSV or Excel file (first worksheet) into a DataFrame."""
    ext = _check_file(path, TABLE_EXTENSIONS)
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    try:
        return pd.read_excel(path, sheet_name=0)
    except ImportError as exc:
        raise ValueError(f"读取Excel所需依赖缺失：{exc}") from exc


def save_table(df, path):
    """Save a DataFrame to .csv or .xlsx according to the file extension."""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError("保存仅支持 .csv 或 .xlsx 格式。")
    return path


def infer_kind(series):
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if is_bool_dtype(series):
        return "分类型"
    if is_numeric_dtype(series):
        return "数值型"
    if is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.astype(str).head(200)
    numeric_parsed = pd.to_numeric(sample, errors="coerce")
    if numeric_parsed.notna().all():
        return "数值型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def metadata_table(df):
    """Field names, data types and missing value statistics."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_kind(series),
            "原始类型": str(series.dtype),
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows)


def preview(df, n=10):
    """Return the first n rows of the DataFrame."""
    return df.head(n)
