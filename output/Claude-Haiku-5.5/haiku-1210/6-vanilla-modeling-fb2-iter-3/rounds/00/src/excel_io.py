"""Excel 数据读取、工作簿信息解析、元数据解析与数据预览。"""

import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.9


@dataclass
class WorksheetInfo:
    """工作表信息。"""
    name: str
    index: int
    row_count: int
    column_count: int


@dataclass
class WorkbookInfo:
    """工作簿信息。"""
    file_path: str
    file_format: str
    worksheet_count: int
    worksheets: list = field(default_factory=list)


def _coerce_numeric_text(df: pd.DataFrame) -> pd.DataFrame:
    """将全部为数字文本的 object 列转换为数值列。"""
    for col in df.columns:
        series = df[col]
        if series.dtype == object and series.notna().any():
            converted = pd.to_numeric(series, errors="coerce")
            if converted.notna().sum() == series.notna().sum():
                df[col] = converted
    return df


def read_all_sheets(path: str) -> dict[str, pd.DataFrame]:
    """读取 Excel 文件中的全部工作表，返回 {工作表名: DataFrame}。"""
    try:
        raw = pd.read_excel(path, sheet_name=None)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要额外的解析支持，请将文件另存为 .xlsx 格式后重试。") from exc
    sheets: dict[str, pd.DataFrame] = {}
    for name, df in raw.items():
        df = df.dropna(how="all").reset_index(drop=True)
        df.columns = [str(c) for c in df.columns]
        sheets[str(name)] = _coerce_numeric_text(df)
    if not sheets:
        raise ValueError("该文件中没有任何工作表。")
    return sheets


def build_workbook_info(path: str, sheets: dict[str, pd.DataFrame]) -> WorkbookInfo:
    """根据已读取的工作表构建工作簿信息。"""
    file_format = os.path.splitext(path)[1].lower().lstrip(".")
    worksheets = [
        WorksheetInfo(name, index, df.shape[0], df.shape[1])
        for index, (name, df) in enumerate(sheets.items(), 1)
    ]
    return WorkbookInfo(os.path.abspath(path), file_format, len(sheets), worksheets)


def infer_data_type(series: pd.Series) -> str:
    """推断字段数据类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    values = series.dropna()
    if values.empty:
        return "分类型"
    sample = values.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "日期型"
    return "分类型"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段元数据：字段名、数据类型、缺失值比例。"""
    rows = []
    for col in df.columns:
        ratio = float(df[col].isna().mean()) if len(df) else 0.0
        rows.append({
            "字段名": col,
            "数据类型": infer_data_type(df[col]),
            "缺失比例": round(ratio, 4),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """返回前 N 行数据用于预览。"""
    return df.head(rows)
