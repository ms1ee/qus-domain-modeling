"""Excel import, worksheet discovery, metadata parsing and data preview."""

from __future__ import annotations

import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

TYPE_LABELS = {
    "numerical": "数值",
    "categorical": "分类",
    "date": "日期",
}


def _missing_engine_message(path: str) -> str:
    if path.lower().endswith(".xls"):
        return ("读取 .xls 文件需要安装 xlrd 库（本程序仅依赖 pandas/numpy/openpyxl），"
                "请将文件另存为 .xlsx 格式后重试。")
    return "缺少读取Excel文件所需的依赖库，请检查 openpyxl 是否已安装。"


def validate_excel_path(path: str) -> str:
    """Validate an Excel file path and return its absolute form."""
    path = (path or "").strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> list[str]:
    """Return the names of all worksheets in an Excel file."""
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError(_missing_engine_message(path)) from exc
    except Exception as exc:  # noqa: BLE001 - surface readable message to the user
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    if not names:
        raise ValueError("该Excel文件不包含任何工作表。")
    return names


def read_sheets(path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """Read the given worksheets and return them as a name -> DataFrame mapping."""
    result: dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                result[name] = xls.parse(name)
    except ImportError as exc:
        raise ValueError(_missing_engine_message(path)) from exc
    return result


def infer_column_type(series: pd.Series) -> str:
    """Infer the analytical type of a column: numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    return "categorical"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Build a metadata table: field name, dtype, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "原始类型": str(series.dtype),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "缺失数": missing,
            "缺失比例": f"{ratio * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "原始类型", "数据类型", "缺失数", "缺失比例"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return the first n rows of the data."""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
