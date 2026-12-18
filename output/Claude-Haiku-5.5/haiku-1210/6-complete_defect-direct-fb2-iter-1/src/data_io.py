"""Excel import, sheet discovery, column type inference and metadata parsing."""
import os
import warnings
from typing import Dict, List

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_SAMPLE_SIZE = 200
DATE_RATIO_THRESHOLD = 0.9
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def validate_excel_path(path: str) -> str:
    """Validate an Excel file path and return its absolute form."""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise ValueError(f"文件不存在: {cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(cleaned)


def _engine_for(path: str):
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names of an Excel file."""
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError(f"读取该文件缺少必要的依赖库: {exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件: {exc}") from exc


def load_sheet(path: str, sheet_name: str) -> pd.DataFrame:
    """Load one worksheet into a DataFrame with string column names."""
    try:
        df = pd.read_excel(path, sheet_name=sheet_name, engine=_engine_for(path))
    except ImportError as exc:
        raise ValueError(f"读取该文件缺少必要的依赖库: {exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取工作表 '{sheet_name}': {exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    return df


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Load several worksheets at once."""
    return {name: load_sheet(path, name) for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """Infer a column's type: 'numerical', 'categorical' or 'date'."""
    if is_bool_dtype(series):
        return "categorical"
    if is_datetime64_any_dtype(series):
        return "date"
    if is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(DATE_SAMPLE_SIZE)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_RATIO_THRESHOLD:
        return "date"
    return "categorical"


def column_types(df: pd.DataFrame) -> Dict[str, str]:
    """Return a mapping of column name to inferred type key."""
    return {col: infer_column_type(df[col]) for col in df.columns}


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Build a metadata table: field name, dtype, type label, missing statistics."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": str(series.dtype),
            "字段类别": TYPE_LABELS[infer_column_type(series)],
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "字段类别", "缺失数量", "缺失比例"])


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the data."""
    return df.head(n)
