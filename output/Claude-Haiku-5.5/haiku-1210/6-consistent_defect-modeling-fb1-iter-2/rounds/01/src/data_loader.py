"""数据导入与元信息解析：读取 Excel 文件、识别工作表、生成字段元信息与预览。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import pandas as pd

import data_processor as dp

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class DataFile:
    file_name: str
    file_path: str
    file_format: str
    sheet_count: int
    sheet_names: list[str] = field(default_factory=list)


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class FieldInfo:
    name: str
    data_type: str
    distinct_value_count: int
    missing_value_proportion: float
    is_categorical: bool


def open_excel_file(file_path: str) -> DataFile:
    """打开 Excel 文件并识别工作表数量与名称。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path) as workbook:
            sheet_names = [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError("读取该文件缺少必要的解析库（读取 .xls 需要 xlrd），请检查运行环境。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取文件：{exc}") from exc
    if not sheet_names:
        raise ValueError("文件中没有任何工作表。")
    return DataFile(
        file_name=os.path.basename(file_path),
        file_path=os.path.abspath(file_path),
        file_format=extension.lstrip("."),
        sheet_count=len(sheet_names),
        sheet_names=sheet_names,
    )


def read_worksheets(data_file: DataFile, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    result: dict[str, pd.DataFrame] = {}
    with pd.ExcelFile(data_file.file_path) as workbook:
        for name in sheet_names:
            if name not in data_file.sheet_names:
                raise ValueError(f"工作表不存在：{name}")
            frame = workbook.parse(name)
            frame.columns = [str(column) for column in frame.columns]
            result[name] = frame
    return result


def build_worksheet_info(name: str, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, row_count=int(len(df)), column_count=int(len(df.columns)))


def build_field_info(df: pd.DataFrame) -> list[FieldInfo]:
    """解析字段元信息：字段名、数据类型、唯一值数量、缺失比例、是否分类字段。"""
    total = len(df)
    infos: list[FieldInfo] = []
    for column in df.columns:
        series = df[column]
        proportion = float(series.isna().sum()) / total if total else 0.0
        infos.append(FieldInfo(
            name=str(column),
            data_type=dp.infer_data_type(series),
            distinct_value_count=dp.count_distinct(series),
            missing_value_proportion=proportion,
            is_categorical=dp.is_categorical_field(series),
        ))
    return infos


def preview_rows(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    return df.head(rows)
