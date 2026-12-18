"""Excel import: worksheet discovery, loading, metadata parsing and preview."""

import os
import warnings
from typing import Dict, List

import pandas as pd

from utils import ValidationError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值"
TYPE_CATEGORICAL = "分类"
TYPE_DATE = "日期"


def validate_excel_path(raw_path: str) -> str:
    """Validate a user-supplied Excel path and return its absolute form."""
    path = raw_path.strip().strip('"').strip("'")
    if not path:
        raise ValidationError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValidationError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_worksheets(path: str) -> List[str]:
    """Return the names of all worksheets in the workbook."""
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise ValidationError(f"缺少读取Excel所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValidationError(f"无法打开Excel文件：{exc}") from exc
    try:
        names = [str(name) for name in excel.sheet_names]
    finally:
        excel.close()
    if not names:
        raise ValidationError("该Excel文件中没有工作表。")
    return names


def load_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Load the given worksheets into DataFrames keyed by sheet name."""
    loaded: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            df = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise ValidationError(f"缺少读取Excel所需的依赖库：{exc}") from exc
        except Exception as exc:
            raise ValidationError(f"读取工作表 '{name}' 失败：{exc}") from exc
        df.columns = [str(col).strip() for col in df.columns]
        if df.empty:
            raise ValidationError(f"工作表 '{name}' 没有有效数据。")
        loaded[name] = df
    return loaded


def _looks_numeric(non_null: pd.Series) -> bool:
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().all())


def _looks_date(non_null: pd.Series) -> bool:
    sample = non_null.astype(str).head(100)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().all())


def infer_data_type(series: pd.Series) -> str:
    """Classify a column as numeric, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    if _looks_numeric(non_null):
        return TYPE_NUMERIC
    if _looks_date(non_null):
        return TYPE_DATE
    return TYPE_CATEGORICAL


def field_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Metadata table: field name, inferred data type and missing-value rate."""
    rows = []
    for col in df.columns:
        rows.append({
            "字段名": col,
            "数据类型": infer_data_type(df[col]),
            "缺失率": round(float(df[col].isna().mean()), 4),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the data."""
    return df.head(n)
