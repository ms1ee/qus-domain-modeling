"""Excel import, metadata parsing and data preview."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

from src import analysis

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class WorkbookInfo:
    file_path: str
    file_format: str
    sheet_count: int
    sheet_names: List[str]


def validate_excel_path(path: str) -> None:
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def read_workbook_info(path: str) -> WorkbookInfo:
    """Identify worksheet count and names of an Excel workbook."""
    validate_excel_path(path)
    with pd.ExcelFile(path) as xls:
        names = list(xls.sheet_names)
    return WorkbookInfo(
        file_path=os.path.abspath(path),
        file_format=os.path.splitext(path)[1].lower().lstrip("."),
        sheet_count=len(names),
        sheet_names=names,
    )


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets of an Excel workbook."""
    validate_excel_path(path)
    result: Dict[str, pd.DataFrame] = {}
    with pd.ExcelFile(path) as xls:
        for name in sheet_names:
            if name not in xls.sheet_names:
                raise ValueError(f"工作表不存在: {name}")
            result[name] = xls.parse(name)
    return result


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Field names, data types (数值型/分类型/日期型) and missing value proportion."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append(
            {
                "name": str(col),
                "dataType": analysis.infer_field_type(series),
                "missingCount": missing,
                "missingRatio": round(missing / total, 4) if total else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=["name", "dataType", "missingCount", "missingRatio"])


def preview_data(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    """Return the first `rows` rows of the data."""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
