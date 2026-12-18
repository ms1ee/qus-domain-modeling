"""Excel import, worksheet discovery, metadata parsing and data preview."""
from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from field_utils import describe_field

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataImportError(Exception):
    """Raised when a data file cannot be imported; the message is shown to the user."""


@dataclass
class DataFile:
    filePath: str
    fileName: str
    fileFormat: str
    importTime: datetime


@dataclass
class Worksheet:
    name: str
    rowCount: int
    columnCount: int


def open_data_file(path: str) -> DataFile:
    """Validate an Excel file path and return a DataFile description."""
    cleaned = path.strip().strip('"').strip("'")
    full_path = os.path.abspath(os.path.expanduser(cleaned))
    if not os.path.isfile(full_path):
        raise DataImportError(f"文件不存在：{full_path}")
    ext = os.path.splitext(full_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    if ext == ".xls" and importlib.util.find_spec("xlrd") is None:
        raise DataImportError("读取 .xls 文件需要 xlrd 库，当前环境仅提供 pandas、numpy、openpyxl，"
                              "请将文件另存为 .xlsx 后再导入。")
    return DataFile(full_path, os.path.basename(full_path), ext[1:], datetime.now())


def list_worksheets(data_file: DataFile) -> list:
    """Return the names of all worksheets in the workbook."""
    try:
        with pd.ExcelFile(data_file.filePath) as workbook:
            names = list(workbook.sheet_names)
    except Exception as exc:
        raise DataImportError(f"无法解析工作簿：{exc}") from exc
    if not names:
        raise DataImportError("工作簿中没有任何工作表。")
    return names


def import_worksheets(data_file: DataFile, sheet_names: list) -> dict:
    """Read the selected worksheets; returns {sheet name: DataFrame}."""
    try:
        frames = pd.read_excel(data_file.filePath, sheet_name=list(sheet_names))
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return {name: frames[name] for name in sheet_names}


def build_worksheet(name: str, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, rowCount=int(len(df)), columnCount=int(df.shape[1]))


def get_metadata(df: pd.DataFrame) -> list:
    """Metadata of every field: name, data type, missing ratio, distinct count, categorical flag."""
    return [describe_field(str(column), df[column]) for column in df.columns]


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    if rows <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
