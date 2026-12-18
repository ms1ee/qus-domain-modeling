"""Excel/CSV input-output, metadata extraction, preview and export helpers."""

from __future__ import annotations

import codecs
import datetime as dt
import os
import warnings
from typing import Dict, List

import pandas as pd

EXCEL_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"
DATE_PARSE_RATIO = 0.9


def validate_excel_path(path: str) -> str:
    """Return a cleaned path if it points to an existing .xlsx/.xls file."""
    cleaned = (path or "").strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in EXCEL_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 或 .xls 文件。")
    return cleaned


def _import_error_message(path: str, exc: Exception) -> str:
    if path.lower().endswith(".xls"):
        return ("读取 .xls 文件需要 xlrd 库（本程序仅依赖 pandas、numpy、openpyxl），"
                "请将文件另存为 .xlsx 格式后重试。")
    return f"读取 Excel 文件所需的依赖缺失：{exc}"


def list_sheet_names(path: str) -> List[str]:
    """Return the names of all worksheets in the workbook."""
    path = validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ImportError(_import_error_message(path, exc)) from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def read_sheets(path: str, sheet_names) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets. Fully empty rows and columns are ignored."""
    path = validate_excel_path(path)
    names = list(sheet_names)
    if not names:
        raise ValueError("未选择任何工作表。")
    try:
        raw = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ImportError(_import_error_message(path, exc)) from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    result: Dict[str, pd.DataFrame] = {}
    for name in names:
        df = raw[name].dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
        df.columns = [str(c).strip() for c in df.columns]
        result[name] = df
    return result


def infer_column_type(series: pd.Series) -> str:
    """Infer whether a column is numerical, categorical or date."""
    values = series.dropna()
    if values.empty:
        return CATEGORICAL_TYPE
    if pd.api.types.is_bool_dtype(values):
        return CATEGORICAL_TYPE
    if pd.api.types.is_datetime64_any_dtype(values):
        return DATE_TYPE
    if pd.api.types.is_numeric_dtype(values):
        return NUMERIC_TYPE
    if all(isinstance(v, (dt.date, dt.datetime)) for v in values):
        return DATE_TYPE
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().all():
        return NUMERIC_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_RATIO:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def columns_by_type(df: pd.DataFrame, type_name: str) -> List[str]:
    return [str(c) for c in df.columns if infer_column_type(df[c]) == type_name]


def _ratio(count: int, total: int) -> str:
    return f"{count / total * 100:.2f}%" if total else "0.00%"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field name, inferred data type, non-missing count, missing count and missing ratio."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": _ratio(missing, total),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数量", "缺失数量", "缺失比例"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def export_excel(sheets: Dict[str, pd.DataFrame], path: str) -> str:
    """Write one or more DataFrames to an .xlsx workbook (sheet names must be legal)."""
    if not sheets:
        raise ValueError("没有可导出的数据。")
    ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=str(name)[:31], index=False)
    return path


def export_csv(df: pd.DataFrame, path: str, sep: str = ",", encoding: str = "utf-8-sig") -> str:
    validate_encoding(encoding)
    ensure_parent_dir(path)
    df.to_csv(path, sep=sep, index=False, encoding=encoding)
    return path
