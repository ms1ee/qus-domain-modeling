"""Excel import, sheet discovery, column type inference and metadata parsing."""

import os
import warnings
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """Raised when a data file cannot be read or validated."""


def validate_file_path(path: str) -> None:
    """Check that the file exists and has a supported extension."""
    if not path or not os.path.isfile(path):
        raise DataImportError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names contained in an Excel file."""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要安装 xlrd 库，当前环境不可用。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取文件：{exc}") from exc


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Load the selected worksheets into a dict of DataFrames."""
    validate_file_path(path)
    if not sheet_names:
        raise DataImportError("未选择任何工作表。")
    datasets: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                datasets[name] = pd.read_excel(xls, sheet_name=name)
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要安装 xlrd 库，当前环境不可用。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return datasets


def infer_column_type(series: pd.Series) -> str:
    """Classify a column as 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(200)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return "date"
    except Exception:
        pass
    return "categorical"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Build a metadata table: field name, dtype, inferred type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = f"{missing / total * 100:.2f}%" if total else "0.00%"
        rows.append({
            "字段名": str(col),
            "原始数据类型": str(series.dtype),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "缺失数量": missing,
            "缺失比例": ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "原始数据类型", "数据类型", "缺失数量", "缺失比例"])
