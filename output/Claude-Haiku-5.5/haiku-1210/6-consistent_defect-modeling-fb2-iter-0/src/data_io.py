"""Excel 文件导入、工作表识别与数据元数据解析。"""
import os
from dataclasses import dataclass

import pandas as pd

from analysis import field_metadata, record_missing_summary
from validators import ValidationError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class DataFile:
    file_path: str
    format: str
    sheet_count: int


def validate_file_path(path_text):
    """校验文件路径存在且为 .xlsx/.xls 格式，返回绝对路径。"""
    path = path_text.strip().strip('"').strip("'")
    if not path:
        raise ValidationError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValidationError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValidationError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_worksheets(path):
    """识别 Excel 文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ValidationError("读取 .xls 文件需要安装 xlrd 库，请改用 .xlsx 文件。") from exc
    except Exception as exc:
        raise ValidationError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise ValidationError("该文件中没有任何工作表。")
    return names


def build_data_file(path, sheet_count):
    return DataFile(path, os.path.splitext(path)[1].lower().lstrip("."), sheet_count)


def load_worksheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    try:
        with pd.ExcelFile(path) as workbook:
            return {name: workbook.parse(sheet_name=name) for name in sheet_names}
    except Exception as exc:
        raise ValidationError(f"读取工作表失败：{exc}") from exc


def parse_metadata(df):
    """解析数据元数据：字段名、数据类型、唯一值数、缺失率，以及记录级缺失统计。"""
    return {
        "fields": field_metadata(df),
        "records": record_missing_summary(df),
        "row_count": len(df),
        "column_count": len(df.columns),
    }
