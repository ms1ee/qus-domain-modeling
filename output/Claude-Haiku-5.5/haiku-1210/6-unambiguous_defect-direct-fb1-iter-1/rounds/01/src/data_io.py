"""Data import, metadata parsing, mapping-file reading and result-file loading."""
from __future__ import annotations

import os
import warnings
from typing import Dict, List

import pandas as pd

from utils import is_numeric_like

SUPPORTED_EXCEL_EXTENSIONS = (".xlsx", ".xls")
SUPPORTED_RESULT_EXTENSIONS = (".csv", ".xlsx")
DATE_SAMPLE_SIZE = 50
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """Raised when a file cannot be imported or parsed."""


def _excel_engine(path: str):
    return "openpyxl" if os.path.splitext(path)[1].lower() == ".xlsx" else None


def _import_error(path: str, exc: Exception) -> DataImportError:
    if path.lower().endswith(".xls"):
        return DataImportError(
            "读取 .xls 文件需要 xlrd 库（当前环境仅提供 pandas、numpy、openpyxl），"
            "请将文件另存为 .xlsx 后重新导入。")
    return DataImportError(f"读取 Excel 文件依赖缺失：{exc}")


def list_sheet_names(path: str) -> List[str]:
    """Return the worksheet names of an Excel workbook."""
    try:
        with pd.ExcelFile(path, engine=_excel_engine(path)) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise _import_error(path, exc) from exc
    except (ValueError, OSError) as exc:
        raise DataImportError(f"无法打开文件：{exc}") from exc


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the requested worksheets into a dict keyed by sheet name."""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name, engine=_excel_engine(path))
        except ImportError as exc:
            raise _import_error(path, exc) from exc
        except (ValueError, OSError) as exc:
            raise DataImportError(f"读取工作表“{name}”失败：{exc}") from exc
    return result


def _looks_like_date(values: pd.Series) -> bool:
    sample = values.astype(str).head(DATE_SAMPLE_SIZE)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample, errors="raise")
        return True
    except (ValueError, TypeError, OverflowError):
        return False


def classify_column(series: pd.Series) -> str:
    """Classify a column as 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if is_numeric_like(series):
        return "numerical"
    if _looks_like_date(non_null):
        return "date"
    return "categorical"


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Build a metadata table: field name, data type, non-null count, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[classify_column(series)],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def _read_csv(path: str, **kwargs) -> pd.DataFrame:
    try:
        return pd.read_csv(path, encoding="utf-8-sig", **kwargs)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="gbk", **kwargs)


def read_result_file(path: str) -> pd.DataFrame:
    """Load a CSV or XLSX file into a DataFrame."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            return _read_csv(path)
        if ext == ".xlsx":
            return pd.read_excel(path, engine="openpyxl")
    except (OSError, ValueError) as exc:
        raise DataImportError(f"读取文件失败：{exc}") from exc
    raise DataImportError("仅支持读取 CSV 或 XLSX 文件。")


def read_mapping_file(path: str) -> Dict[str, str]:
    """Read a key-value mapping table. First row is the header; column 1 = original value,
    column 2 = new value."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = _read_csv(path, dtype=str)
        elif ext == ".xlsx":
            table = pd.read_excel(path, dtype=str, engine="openpyxl")
        else:
            raise DataImportError("映射表仅支持 CSV 或 XLSX 格式。")
    except (OSError, ValueError) as exc:
        raise DataImportError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise DataImportError("映射表至少需要两列：第1列为原值，第2列为新值。")
    mapping: Dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise DataImportError("映射表中没有有效的映射规则。")
    return mapping
