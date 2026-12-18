"""Excel import, data type inference, metadata parsing and preview helpers."""

from __future__ import annotations

import os
import warnings
from typing import Dict, List

import pandas as pd

NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> str:
    """Normalize and validate an Excel file path."""
    cleaned = os.path.expanduser(path.strip().strip('"'))
    if not cleaned:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise ValueError(f"文件不存在：{cleaned}")
    if not cleaned.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return cleaned


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names contained in the workbook."""
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError(f"读取该文件缺少必要的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the selected worksheets into a dict keyed by sheet name."""
    if not sheet_names:
        raise ValueError("请至少选择一个工作表。")
    try:
        frames = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise ValueError(f"读取该文件缺少必要的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: frames[name] for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """Infer whether a column is numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC_TYPE
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE_TYPE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL_TYPE
    sample = non_null.head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return NUMERIC_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.95:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Build a metadata table: field name, data type, non-null count, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(df[col]),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数量", "缺失数量", "缺失比例"])


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the DataFrame."""
    if n <= 0:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
