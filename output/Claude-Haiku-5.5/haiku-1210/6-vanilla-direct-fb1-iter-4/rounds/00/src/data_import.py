"""Data import and metadata parsing."""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"


def validate_excel_path(path: str) -> None:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")


def list_sheets(path: str) -> list:
    """Return the worksheet names of an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError(f"读取该文件需要额外依赖库：{exc}") from exc


def read_sheet(path: str, sheet_name) -> pd.DataFrame:
    validate_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise RuntimeError(f"读取该文件需要额外依赖库：{exc}") from exc


def read_sheets(path: str, sheet_names: list) -> dict:
    """Read several worksheets. Returns dict sheet name -> DataFrame."""
    return {name: read_sheet(path, name) for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """Classify a column as numerical, categorical or date."""
    if ptypes.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if ptypes.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if ptypes.is_numeric_dtype(series):
        return NUMERIC_TYPE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL_TYPE
    text = non_null.head(100).astype(str).str.strip()
    numeric_ratio = pd.to_numeric(text, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return NUMERIC_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(text, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field names, inferred data types and missing value statistics."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "原始类型": str(series.dtype),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "原始类型",
                                       "非空数量", "缺失数量", "缺失比例"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
