"""Excel import, field type inference, type normalization and metadata parsing."""

import os
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List

import pandas as pd

from . import config


@dataclass
class FieldMeta:
    """Metadata of one field (column)."""
    name: str
    data_type: str          # "numerical" | "text" | "date"
    distinct_count: int
    is_categorical: bool


@dataclass
class MetadataReport:
    """Metadata report of a worksheet."""
    generated_at: datetime
    row_count: int
    column_count: int
    missing_record_count: int
    missing_proportion: float
    fields: List[FieldMeta] = field(default_factory=list)


def check_excel_extension(path: str) -> str:
    """Validate that the file has a supported Excel extension and return it."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in config.SUPPORTED_EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 和 .xls 格式的文件。")
    return ext


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names of an Excel workbook."""
    check_excel_extension(path)
    if not os.path.isfile(path):
        raise ValueError("文件不存在。")
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要的依赖（.xls 需要 xlrd 支持），请另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:  # noqa: BLE001 - surface any reader error in Chinese
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets and normalize their column types."""
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as workbook:
            for name in sheet_names:
                frame = pd.read_excel(workbook, sheet_name=name)
                result[name] = normalize_types(frame)
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要的依赖（.xls 需要 xlrd 支持），请另存为 .xlsx 格式后重试。") from exc
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return result


def _looks_like_date(series: pd.Series) -> bool:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(series.astype(str), errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().mean() >= 0.95)


def infer_field_type(series: pd.Series) -> str:
    """Infer the field type: 'numerical', 'date' or 'text'."""
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    if pd.api.types.is_bool_dtype(non_null):
        return "text"
    if pd.api.types.is_numeric_dtype(non_null):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(non_null):
        return "date"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().all():
        return "numerical"
    if _looks_like_date(non_null):
        return "date"
    return "text"


def normalize_types(df: pd.DataFrame) -> pd.DataFrame:
    """Convert column names to strings and coerce numerical/date columns to proper dtypes."""
    result = df.copy()
    result.columns = [str(c) for c in result.columns]
    for col in result.columns:
        series = result[col]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            continue
        ftype = infer_field_type(series)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if ftype == "numerical":
                result[col] = pd.to_numeric(series, errors="coerce")
            elif ftype == "date" and not pd.api.types.is_datetime64_any_dtype(series):
                result[col] = pd.to_datetime(series, errors="coerce")
    return result


def build_metadata(df: pd.DataFrame) -> MetadataReport:
    """Parse field names, data types, distinct counts, categorical flags and missing proportion."""
    fields: List[FieldMeta] = []
    for col in df.columns:
        series = df[col]
        dtype = infer_field_type(series)
        distinct = int(series.nunique(dropna=True))
        is_cat = dtype == "numerical" and distinct <= config.CATEGORICAL_MAX_DISTINCT
        fields.append(FieldMeta(str(col), dtype, distinct, is_cat))
    missing_mask = df.isna().any(axis=1) if len(df.columns) else pd.Series(dtype=bool)
    missing_count = int(missing_mask.sum())
    total = len(df)
    proportion = missing_count / total if total else 0.0
    return MetadataReport(
        generated_at=datetime.now(),
        row_count=total,
        column_count=len(df.columns),
        missing_record_count=missing_count,
        missing_proportion=proportion,
        fields=fields,
    )


def preview(df: pd.DataFrame, rows: int = config.DEFAULT_PREVIEW_ROWS) -> pd.DataFrame:
    """Return the first N rows of the data."""
    return df.head(rows)
