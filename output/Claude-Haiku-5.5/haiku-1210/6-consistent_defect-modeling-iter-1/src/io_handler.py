"""Excel import, worksheet discovery, and field metadata parsing."""

from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from typing import Any

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
CATEGORICAL_MAX_DISTINCT = 10
DATE_PARSE_THRESHOLD = 0.9
DATE_SEPARATOR_PATTERN = re.compile(r"[-/.:]")

DATA_TYPE_NUMERIC = "数值"
DATA_TYPE_TEXT = "文本"
DATA_TYPE_DATE = "日期"


@dataclass
class DataFile:
    file_path: str
    file_name: str
    file_format: str
    worksheet_count: int


@dataclass
class WorksheetInfo:
    name: str
    row_count: int
    column_count: int


def validate_excel_path(path: str) -> str:
    """Validate an Excel path and return its lowercase extension."""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return extension


def list_worksheets(path: str) -> list[str]:
    """Return the worksheet names contained in an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError(f"读取该文件缺少依赖库（.xls 格式需要 xlrd）：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def read_worksheet(path: str, sheet_name: str) -> pd.DataFrame:
    validate_excel_path(path)
    return pd.read_excel(path, sheet_name=sheet_name)


def read_worksheets(path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """Read several worksheets; returns a mapping from sheet name to DataFrame."""
    return {name: read_worksheet(path, name) for name in sheet_names}


def build_data_file(path: str, worksheet_count: int) -> DataFile:
    extension = os.path.splitext(path)[1].lower()
    return DataFile(
        file_path=os.path.abspath(path),
        file_name=os.path.basename(path),
        file_format=extension.lstrip("."),
        worksheet_count=worksheet_count,
    )


def build_worksheet_info(name: str, df: pd.DataFrame) -> WorksheetInfo:
    return WorksheetInfo(name=str(name), row_count=int(len(df)), column_count=int(df.shape[1]))


def infer_data_type(series: pd.Series) -> str:
    """Classify a column as 数值 / 文本 / 日期."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    if pd.api.types.is_bool_dtype(series):
        return DATA_TYPE_TEXT
    if pd.api.types.is_numeric_dtype(series):
        return DATA_TYPE_NUMERIC
    values = series.dropna()
    if values.empty:
        return DATA_TYPE_TEXT
    texts = values.astype(str)
    separator_ratio = texts.map(lambda t: bool(DATE_SEPARATOR_PATTERN.search(t))).mean()
    if separator_ratio < DATE_PARSE_THRESHOLD:
        return DATA_TYPE_TEXT
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(texts, errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return DATA_TYPE_TEXT
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return DATA_TYPE_DATE
    return DATA_TYPE_TEXT


def analyze_fields(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Parse field metadata: name, data type, distinct count, missing proportion, categorical flag."""
    results: list[dict[str, Any]] = []
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        try:
            distinct = int(series.nunique(dropna=True))
        except TypeError:
            distinct = int(series.astype(str).nunique(dropna=True))
        missing = float(series.isna().mean()) if len(df) else 0.0
        is_categorical = data_type == DATA_TYPE_NUMERIC and distinct <= CATEGORICAL_MAX_DISTINCT
        results.append({
            "name": str(column),
            "dataType": data_type,
            "distinctValueCount": distinct,
            "missingProportion": missing,
            "isCategorical": is_categorical,
        })
    return results
