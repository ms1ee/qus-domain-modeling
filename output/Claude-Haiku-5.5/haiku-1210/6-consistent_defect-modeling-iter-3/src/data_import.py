"""数据导入与元数据解析模块：读取Excel工作表、解析字段元数据。"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import pandas as pd

from validators import parse_file_path

SUPPORTED_EXTENSIONS: Tuple[str, ...] = (".xlsx", ".xls")
CATEGORY_THRESHOLD = 10  # 不同取值数不超过该值的数值字段视为分类字段
DATA_TYPE_NUMERIC = "数值"
DATA_TYPE_TEXT = "文本"
DATA_TYPE_DATE = "日期"


@dataclass
class DataFile:
    file_path: str
    format: str


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class FieldMetadata:
    name: str
    data_type: str
    missing_ratio: float
    distinct_count: int
    is_categorical: bool


def open_data_file(path: str) -> DataFile:
    """校验并打开数据文件路径，返回 DataFile。"""
    abs_path = parse_file_path(path, SUPPORTED_EXTENSIONS)
    ext = abs_path.lower().rsplit(".", 1)[-1]
    return DataFile(file_path=abs_path, format=ext)


def list_sheet_names(data_file: DataFile) -> List[str]:
    """返回Excel文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(data_file.file_path) as xls:
            return [str(name) for name in xls.sheet_names]
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请改用 .xlsx 文件。") from None
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from None


def load_worksheet(data_file: DataFile, sheet_name: str) -> Tuple[pd.DataFrame, Worksheet]:
    """读取单个工作表，返回数据与工作表信息。"""
    try:
        df = pd.read_excel(data_file.file_path, sheet_name=sheet_name)
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请改用 .xlsx 文件。") from None
    except Exception as exc:
        raise ValueError(f"读取工作表 '{sheet_name}' 失败：{exc}") from None
    df.columns = [str(col) for col in df.columns]
    worksheet = Worksheet(name=sheet_name, row_count=len(df), column_count=df.shape[1])
    return df, worksheet


def load_worksheets(data_file: DataFile, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表。"""
    datasets: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        df, _ = load_worksheet(data_file, name)
        datasets[name] = df
    return datasets


def infer_data_type(series: pd.Series) -> str:
    """判定字段类型：数值 / 文本 / 日期。布尔字段视为文本。"""
    if pd.api.types.is_bool_dtype(series):
        return DATA_TYPE_TEXT
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return DATA_TYPE_NUMERIC
    non_null = series.dropna()
    if not non_null.empty and all(
        isinstance(value, (_dt.date, _dt.datetime, pd.Timestamp)) for value in non_null
    ):
        return DATA_TYPE_DATE
    return DATA_TYPE_TEXT


def compute_field_metadata(df: pd.DataFrame) -> List[FieldMetadata]:
    """解析每个字段的名称、类型、缺失比例、不同取值数与是否分类字段。

    文本字段不作为分类字段；数值字段且不同取值数不超过阈值时为分类字段。
    """
    total = len(df)
    metadata: List[FieldMetadata] = []
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        distinct = int(series.nunique(dropna=True))
        missing_ratio = float(series.isna().sum() / total) if total else 0.0
        is_categorical = data_type == DATA_TYPE_NUMERIC and distinct <= CATEGORY_THRESHOLD
        metadata.append(FieldMetadata(
            name=str(column),
            data_type=data_type,
            missing_ratio=missing_ratio,
            distinct_count=distinct,
            is_categorical=is_categorical,
        ))
    return metadata
