"""Excel import, worksheet discovery, metadata parsing and column type inference."""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERIC = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"


def validate_excel_path(path):
    """Validate an Excel file path and return its absolute form."""
    path = path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path):
    """Return the list of worksheet names in an Excel file."""
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该 Excel 文件所需的解析库不可用（.xls 格式需要 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    if not names:
        raise ValueError("该Excel文件中没有任何工作表。")
    return names


def read_worksheets(path, sheet_names):
    """Read the given worksheets and return a dict of sheet name -> DataFrame."""
    result = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                result[name] = pd.read_excel(xls, sheet_name=name)
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return result


def infer_column_type(series):
    """Infer whether a column is numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.head(100)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE
    return CATEGORICAL


def column_types(df):
    """Return a dict mapping each column name to its inferred type."""
    return {col: infer_column_type(df[col]) for col in df.columns}


def get_metadata(df):
    """Build a metadata table: field name, storage type, inferred type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "存储类型": str(df[col].dtype),
            "数据类型": infer_column_type(df[col]),
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows)


def preview(df, n):
    """Return the first n rows of the DataFrame."""
    return df.head(n)
