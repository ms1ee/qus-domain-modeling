"""数据导入与元数据解析模块。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

ENGINE_BY_EXTENSION = {".xlsx": "openpyxl", ".xls": "xlrd"}
CATEGORICAL_DISTINCT_THRESHOLD = 10


@dataclass
class Worksheet:
    name: str
    df: pd.DataFrame
    selected: bool = False

    @property
    def row_count(self) -> int:
        return int(self.df.shape[0])

    @property
    def column_count(self) -> int:
        return int(self.df.shape[1])


@dataclass
class Workbook:
    file_path: str
    format: str
    sheet_count: int
    imported_at: datetime
    worksheets: dict = field(default_factory=dict)

    def sheet_names(self) -> list:
        return list(self.worksheets.keys())


@dataclass
class FieldInfo:
    name: str
    data_type: str
    distinct_count: int
    missing_ratio: float
    is_categorical: bool


def load_workbook(file_path: str) -> Workbook:
    """读取 Excel 文件的全部工作表。"""
    path = (file_path or "").strip()
    if not path:
        raise ValueError("文件路径不能为空。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in ENGINE_BY_EXTENSION:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")

    engine = ENGINE_BY_EXTENSION[ext]
    try:
        with pd.ExcelFile(path, engine=engine) as excel:
            sheet_names = list(excel.sheet_names)
            frames = {name: excel.parse(name) for name in sheet_names}
    except ImportError as exc:
        raise ImportError(
            f"当前环境无法读取 {ext} 文件（缺少 {engine} 依赖），请另存为 .xlsx 格式后重试。"
        ) from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc

    worksheets = {}
    for name, df in frames.items():
        frame = df.copy()
        frame.columns = [str(c) for c in frame.columns]
        worksheets[name] = Worksheet(name=name, df=frame)

    return Workbook(
        file_path=os.path.abspath(path),
        format=ext.lstrip("."),
        sheet_count=len(sheet_names),
        imported_at=datetime.now(),
        worksheets=worksheets,
    )


def classify_data_type(series: pd.Series) -> str:
    """返回字段数据类型：数值 / 日期 / 文本。"""
    if pd.api.types.is_bool_dtype(series):
        return "文本"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    return "文本"


def get_fields(df: pd.DataFrame) -> list:
    """解析数据元信息：字段名、数据类型、唯一值数量、缺失比例、是否分类字段。"""
    fields = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type = classify_data_type(series)
        distinct = int(series.nunique(dropna=True))
        missing_ratio = float(series.isna().mean()) if total else 0.0
        is_categorical = data_type == "数值" and distinct <= CATEGORICAL_DISTINCT_THRESHOLD
        fields.append(
            FieldInfo(
                name=str(column),
                data_type=data_type,
                distinct_count=distinct,
                missing_ratio=missing_ratio,
                is_categorical=is_categorical,
            )
        )
    return fields
