"""Excel import, metadata parsing and data preview utilities."""
from __future__ import annotations

import os
import warnings
from typing import Dict, List, Optional, Sequence

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.8
TYPE_NUMERICAL = "numerical"
TYPE_CATEGORICAL = "categorical"
TYPE_DATE = "date"
TYPE_LABELS = {
    TYPE_NUMERICAL: "数值型",
    TYPE_CATEGORICAL: "分类型",
    TYPE_DATE: "日期型",
}
METADATA_COLUMNS = ["字段名", "数据类型", "存储类型", "缺失数量", "缺失比例"]


class DataLoadError(Exception):
    """Raised when a file or worksheet cannot be loaded."""


def validate_file_path(file_path: str) -> str:
    """Validate an Excel file path and return its absolute form."""
    if not isinstance(file_path, str) or not file_path.strip():
        raise DataLoadError("文件路径不能为空。")
    cleaned = file_path.strip().strip('"').strip("'")
    path = os.path.abspath(os.path.expanduser(cleaned))
    if not os.path.isfile(path):
        raise DataLoadError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheet_names(file_path: str) -> List[str]:
    """Return the names of all worksheets in an Excel file."""
    path = validate_file_path(file_path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataLoadError(f"缺少读取Excel所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(file_path: str, sheet_names: Optional[Sequence[str]] = None) -> Dict[str, pd.DataFrame]:
    """Load one, several or all worksheets of an Excel file."""
    path = validate_file_path(file_path)
    available = list_sheet_names(path)
    if sheet_names is None:
        targets = list(available)
    else:
        targets = []
        for name in sheet_names:
            if name not in targets:
                targets.append(name)
        if not targets:
            raise DataLoadError("至少需要选择一个工作表。")
        unknown = [name for name in targets if name not in available]
        if unknown:
            raise DataLoadError(f"工作表不存在：{'、'.join(str(n) for n in unknown)}")
    try:
        frames = pd.read_excel(path, sheet_name=targets)
    except ImportError as exc:
        raise DataLoadError(f"缺少读取Excel所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"读取工作表失败：{exc}") from exc
    return {name: frames[name] for name in targets}


def classify_column(series: pd.Series) -> str:
    """Classify a column as numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            numeric = pd.to_numeric(non_null, errors="coerce")
            if numeric.notna().all():
                return TYPE_NUMERICAL
            texts = non_null.astype(str)
            has_digit = texts.str.contains(r"\d", regex=True)
            if not has_digit.any():
                return TYPE_CATEGORICAL
            parsed = pd.to_datetime(texts, errors="coerce")
            valid = parsed.notna() & has_digit
            if float(valid.mean()) >= DATE_PARSE_THRESHOLD:
                return TYPE_DATE
        except (ValueError, TypeError, OverflowError):
            return TYPE_CATEGORICAL
    return TYPE_CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Return metadata (field name, type, storage type, missing count and ratio) for each field."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[classify_column(series)],
            "存储类型": str(series.dtype),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=METADATA_COLUMNS)


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return the first n rows of the data."""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须是正整数。")
    return df.head(n)
