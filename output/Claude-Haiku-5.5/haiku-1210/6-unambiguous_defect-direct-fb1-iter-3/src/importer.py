"""Excel import, worksheet discovery and metadata parsing."""
import os
import warnings
from typing import Dict, List

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def validate_excel_path(path: str) -> None:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def _import_error(exc: Exception, path: str) -> ImportError:
    if path.lower().endswith(".xls"):
        return ImportError("读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 后重试。")
    return ImportError(f"读取 Excel 文件失败：{exc}")


def list_sheets(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    validate_excel_path(path)
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise _import_error(exc, path) from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def load_sheet(path: str, sheet_name: str) -> pd.DataFrame:
    """Load one worksheet into a DataFrame."""
    validate_excel_path(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise _import_error(exc, path) from exc
    df.columns = [str(c) for c in df.columns]
    return df


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Batch import several worksheets."""
    return {name: load_sheet(path, name) for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if ptypes.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if ptypes.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if ptypes.is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def column_types(df: pd.DataFrame) -> Dict[str, str]:
    return {col: infer_column_type(df[col]) for col in df.columns}


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field names, data types and missing-value proportions."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": infer_column_type(df[col]),
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
