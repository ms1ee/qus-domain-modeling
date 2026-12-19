"""Excel import, worksheet discovery, metadata parsing and data preview."""

import os
import warnings

import pandas as pd

EXCEL_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_RATIO = 0.95
DATE_RATIO = 0.90
SAMPLE_SIZE = 200


def _check_excel_path(path):
    if not os.path.isfile(path):
        raise ValueError("文件不存在。")
    if os.path.splitext(path)[1].lower() not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式文件。")


def list_sheet_names(path):
    """Return the list of worksheet names in an Excel file."""
    _check_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc


def load_sheet(path, sheet_name):
    """Load one worksheet into a DataFrame."""
    _check_excel_path(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    df.columns = [str(c).strip() for c in df.columns]
    return df


def load_sheets(path, sheet_names):
    """Batch import several worksheets. Returns dict: sheet name -> DataFrame."""
    return {name: load_sheet(path, name) for name in sheet_names}


def _parse_datetime(values):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(values, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(values, errors="coerce")


def infer_column_type(series):
    """Classify a field as 数值 (numerical), 日期 (date) or 分类 (categorical)."""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    non_null = series.dropna()
    if non_null.empty:
        return "分类"
    sample = non_null.head(SAMPLE_SIZE)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= NUMERIC_RATIO:
        return "数值"
    parsed = _parse_datetime(sample.astype(str))
    if parsed.notna().mean() >= DATE_RATIO:
        return "日期"
    return "分类"


def build_metadata(df):
    """Return a DataFrame describing field names, data types and missing proportions."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows)


def preview_data(df, n):
    """Return the first n rows of the data."""
    return df.head(n)
