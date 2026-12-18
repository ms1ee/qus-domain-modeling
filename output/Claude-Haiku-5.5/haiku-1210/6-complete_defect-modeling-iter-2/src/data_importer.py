"""Excel import, worksheet discovery, data type inference and preview helpers."""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

DATA_TYPE_LABELS = {
    "numerical": "数值型",
    "categorical": "分类型",
    "date": "日期型",
}


@dataclass
class DataFile:
    filePath: str
    fileFormat: str
    sheetCount: int


@dataclass
class Worksheet:
    name: str
    rowCount: int
    columnCount: int
    isSelected: bool = False


def validate_excel_path(path: str) -> str:
    """Validate that the path exists and has a supported Excel extension."""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned:
        raise ValueError("文件路径不能为空")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"文件不存在：{cleaned}")
    extension = os.path.splitext(cleaned)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("文件格式不支持，仅支持 .xlsx 或 .xls 文件")
    return os.path.abspath(cleaned)


def list_worksheet_names(path: str) -> List[str]:
    """Return the names of all worksheets in the workbook."""
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，请转换为 .xlsx 格式后重试") from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def parse_sheet_selection(text: str, sheet_names: List[str]) -> List[str]:
    """Parse a selection such as '1,3' or 'all' into worksheet names."""
    stripped = text.strip()
    if stripped.lower() in ("all", "全部"):
        return list(sheet_names)
    selected: List[str] = []
    for token in re.split(r"[,，]", stripped):
        token = token.strip()
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(sheet_names):
            name = sheet_names[int(token) - 1]
        elif token in sheet_names:
            name = token
        else:
            raise ValueError(f"无效的工作表：{token}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("请至少选择一个工作表")
    return selected


def load_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets into DataFrames."""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise RuntimeError("读取 .xls 文件需要安装 xlrd 库，请转换为 .xlsx 格式后重试") from exc
    return result


def infer_data_type(series: pd.Series) -> str:
    """Infer a field's type: 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    numeric_ratio = pd.to_numeric(non_null, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.8:
        return "date"
    return "categorical"


def field_metadata(df: pd.DataFrame) -> List[dict]:
    """Return metadata for each field: name, data type and missing value proportion."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = float(series.isna().mean()) if total else 0.0
        rows.append({
            "name": str(column),
            "dataType": infer_data_type(series),
            "missingValueProportion": round(missing, 4),
        })
    return rows


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the DataFrame."""
    if n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
