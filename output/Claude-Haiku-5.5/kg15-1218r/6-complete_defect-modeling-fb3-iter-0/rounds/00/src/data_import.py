"""Data import, metadata parsing and data preview."""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
FIELD_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}
NUMERIC_RATIO_THRESHOLD = 0.95
DATE_RATIO_THRESHOLD = 0.9
DATE_SAMPLE_SIZE = 200


def validate_excel_path(path):
    """Check that the path exists and has a supported Excel extension."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return path


def _engine_for(path):
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_sheets(path):
    """Return the list of worksheet names in an Excel workbook."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 格式") from exc


def read_sheet(path, sheet_name):
    """Read one worksheet into a DataFrame."""
    validate_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name, engine=_engine_for(path))
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 格式") from exc


def read_sheets(path, sheet_names):
    """Read several worksheets; returns a dict of sheet name -> DataFrame."""
    if not sheet_names:
        raise ValueError("未选择任何工作表")
    return {name: read_sheet(path, name) for name in sheet_names}


def _date_ratio(series):
    """Share of sampled non-null values that parse as dates."""
    sample = series.dropna().astype(str).head(DATE_SAMPLE_SIZE)
    if sample.empty:
        return 0.0
    pattern_ok = sample.str.contains(r"\d{1,4}\s*[-/.年]\s*\d{1,2}", regex=True)
    if pattern_ok.mean() < DATE_RATIO_THRESHOLD:
        return 0.0
    cleaned = sample.str.replace("年", "-", regex=False).str.replace("月", "-", regex=False)
    cleaned = cleaned.str.replace("日", "", regex=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(cleaned, errors="coerce")
    return float(parsed.notna().mean())


def infer_field_type(series):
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
    numeric_ratio = pd.to_numeric(non_null, errors="coerce").notna().mean()
    if numeric_ratio >= NUMERIC_RATIO_THRESHOLD:
        return "numerical"
    if _date_ratio(non_null) >= DATE_RATIO_THRESHOLD:
        return "date"
    return "categorical"


def build_metadata(df):
    """Return a metadata table: field name, data type, missing count and missing rate."""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        kind = infer_field_type(df[column])
        rows.append({
            "字段名": column,
            "数据类型": FIELD_TYPE_LABELS[kind],
            "缺失数": missing,
            "缺失率": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失率"])


def overall_missing_ratio(df):
    """Share of missing cells in the whole DataFrame."""
    if df.size == 0:
        return 0.0
    return float(df.isna().sum().sum()) / float(df.size)


def preview(df, n=10):
    """Return the first n rows of the DataFrame."""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
