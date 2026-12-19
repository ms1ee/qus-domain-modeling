"""Excel import, worksheet discovery, metadata parsing and preview."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import pandas as pd

from src.analysis import infer_field_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class WorkbookInfo:
    file_name: str
    file_path: str
    file_format: str
    sheet_count: int
    sheet_names: list = field(default_factory=list)


def open_workbook(path: str) -> WorkbookInfo:
    """Validate an Excel file path and discover its worksheets."""
    if not path or not path.strip():
        raise ValueError("文件路径不能为空")
    abs_path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if not os.path.isfile(abs_path):
        raise ValueError("文件不存在，请检查路径")
    ext = os.path.splitext(abs_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    try:
        names = list(pd.ExcelFile(abs_path).sheet_names)
    except Exception as exc:
        raise ValueError(f"无法解析Excel文件: {exc}") from exc
    if not names:
        raise ValueError("该文件不包含任何工作表")
    return WorkbookInfo(
        file_name=os.path.basename(abs_path),
        file_path=abs_path,
        file_format=ext.lstrip("."),
        sheet_count=len(names),
        sheet_names=names,
    )


def read_worksheets(path: str, sheet_names: list) -> dict[str, pd.DataFrame]:
    """Read one or more worksheets into a dict of DataFrames."""
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise ValueError(f"读取工作表 {name} 失败: {exc}") from exc
    return result


def get_field_metadata(df: pd.DataFrame) -> list[dict]:
    """Field names, data types (数值型/分类型/日期型) and missing value proportions."""
    total = len(df)
    metadata = []
    for col in df.columns:
        series = df[col]
        metadata.append({
            "name": str(col),
            "data_type": infer_field_type(series),
            "missing_rate": float(series.isna().mean()) if total else 0.0,
        })
    return metadata


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of df."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
