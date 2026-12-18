"""数据导入与元数据解析模块。"""
import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

from models import SUPPORTED_EXTENSIONS, DataFile, FieldMetadata, Worksheet

DEFAULT_PREVIEW_ROWS = 10


class DataLoadError(Exception):
    """数据加载相关错误。"""


def open_data_file(file_path):
    """校验并打开数据文件，返回 DataFile 描述对象。"""
    if not os.path.isfile(file_path):
        raise DataLoadError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("不支持的文件格式，仅支持 .xlsx 和 .xls")
    names = list_worksheet_names(file_path)
    return DataFile(
        filePath=os.path.abspath(file_path),
        fileName=os.path.basename(file_path),
        format=ext[1:],
        worksheetCount=len(names),
    )


def list_worksheet_names(file_path):
    """自动识别工作表数量与名称。"""
    try:
        excel = pd.ExcelFile(file_path)
        return list(excel.sheet_names)
    except ImportError as exc:
        raise DataLoadError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取文件：{exc}") from exc


def read_worksheet(file_path, sheet_name):
    """读取指定工作表为 DataFrame。"""
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataLoadError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:
        raise DataLoadError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc


def get_worksheet_info(file_path, sheet_name, index):
    """返回工作表的基本信息（行数、列数）。"""
    df = read_worksheet(file_path, sheet_name)
    return Worksheet(name=str(sheet_name), index=index,
                     rowCount=int(df.shape[0]), columnCount=int(df.shape[1]))


def detect_data_type(series):
    """识别字段类型：numerical / categorical / date。"""
    if is_bool_dtype(series):
        return "categorical"
    if is_datetime64_any_dtype(series):
        return "date"
    if is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def field_metadata(df):
    """解析字段名、数据类型与缺失值比例。"""
    total = len(df)
    result = []
    for column in df.columns:
        series = df[column]
        missing_rate = float(series.isna().sum()) / total if total else 0.0
        result.append(FieldMetadata(name=str(column),
                                    dataType=detect_data_type(series),
                                    missingRate=missing_rate))
    return result


def preview(df, rows=DEFAULT_PREVIEW_ROWS):
    """返回前 N 行数据预览。"""
    if rows <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(rows)
