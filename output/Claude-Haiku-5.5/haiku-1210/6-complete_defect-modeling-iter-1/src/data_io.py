"""Excel import, worksheet discovery, field type inference and metadata parsing."""

import os
import warnings
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
FIELD_TYPE_NUMERICAL = "numerical"
FIELD_TYPE_CATEGORICAL = "categorical"
FIELD_TYPE_DATE = "date"
FIELD_TYPE_LABELS = {
    FIELD_TYPE_NUMERICAL: "数值型",
    FIELD_TYPE_CATEGORICAL: "分类型",
    FIELD_TYPE_DATE: "日期型",
}


class DataFileError(ValueError):
    """Raised when an input workbook cannot be accepted or read."""


@dataclass
class DataFile:
    """A workbook file on disk."""
    file_path: str
    format: str
    sheet_count: int


@dataclass
class Worksheet:
    """Summary of one worksheet."""
    name: str
    row_count: int
    column_count: int
    is_selected: bool = False


def validate_excel_path(file_path: str) -> str:
    """Check that the file exists and has a supported extension. Returns the extension."""
    if not file_path or not os.path.isfile(file_path):
        raise DataFileError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataFileError("仅支持 .xlsx 或 .xls 格式的文件。")
    return ext


def list_sheet_names(file_path: str) -> List[str]:
    """Return the names of all worksheets in the workbook."""
    try:
        with pd.ExcelFile(file_path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise DataFileError("读取该文件缺少必要组件（.xls 需要安装 xlrd），请转换为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise DataFileError(f"无法读取 Excel 文件：{exc}") from exc


def load_data_file(file_path: str) -> DataFile:
    """Validate the file and describe it."""
    ext = validate_excel_path(file_path)
    names = list_sheet_names(file_path)
    return DataFile(os.path.abspath(file_path), ext.lstrip("."), len(names))


def read_worksheets(file_path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the requested worksheets into DataFrames."""
    frames: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(file_path) as workbook:
            for name in sheet_names:
                frames[name] = workbook.parse(sheet_name=name)
    except ImportError as exc:
        raise DataFileError("读取该文件缺少必要组件（.xls 需要安装 xlrd）。") from exc
    except Exception as exc:
        raise DataFileError(f"读取工作表失败：{exc}") from exc
    return frames


def create_worksheet(name: str, df: pd.DataFrame, is_selected: bool = True) -> Worksheet:
    """Build a Worksheet descriptor from a DataFrame."""
    return Worksheet(name=name, row_count=int(df.shape[0]),
                     column_count=int(df.shape[1]), is_selected=is_selected)


def _looks_like_date(values: pd.Series) -> bool:
    sample = values.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= 0.9)


def infer_field_type(series: pd.Series) -> str:
    """Infer the field type: numerical, categorical or date."""
    if ptypes.is_bool_dtype(series):
        return FIELD_TYPE_CATEGORICAL
    if ptypes.is_datetime64_any_dtype(series):
        return FIELD_TYPE_DATE
    if ptypes.is_numeric_dtype(series):
        return FIELD_TYPE_NUMERICAL
    values = series.dropna()
    if values.empty:
        return FIELD_TYPE_CATEGORICAL
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().all():
        return FIELD_TYPE_NUMERICAL
    if _looks_like_date(values):
        return FIELD_TYPE_DATE
    return FIELD_TYPE_CATEGORICAL


def get_field_types(df: pd.DataFrame) -> Dict[str, str]:
    """Map each column to its inferred field type."""
    return {col: infer_field_type(df[col]) for col in df.columns}


def missing_ratio(series: pd.Series) -> float:
    """Proportion of missing values in a series."""
    if len(series) == 0:
        return 0.0
    return float(series.isna().mean())


def get_field_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Return field name, data type and missing ratio for every column."""
    types = get_field_types(df)
    rows = []
    for col in df.columns:
        rows.append({
            "字段名": str(col),
            "数据类型": FIELD_TYPE_LABELS[types[col]],
            "缺失比例": round(missing_ratio(df[col]), 4),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Return the first n rows."""
    return df.head(n)
