"""Excel 数据导入、工作表识别、预览与元数据解析。"""

import os
import warnings
from dataclasses import dataclass, field

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
CATEGORY_THRESHOLD = 10          # 唯一值个数不超过该值的数值字段视为分类字段
DATA_NUMERIC = "数值型"
DATA_TEXT = "文本型"
DATA_DATE = "日期型"


class DataImportError(Exception):
    """数据导入或读取失败。"""


@dataclass
class ExcelFileInfo:
    filePath: str
    fileName: str
    format: str
    worksheetCount: int
    sheetNames: list = field(default_factory=list)


@dataclass
class WorksheetInfo:
    name: str
    rowCount: int
    columnCount: int


@dataclass
class FieldInfo:
    name: str
    dataType: str
    missingProportion: float
    distinctValueCount: int
    isCategorical: bool


def load_excel_file(file_path):
    """读取 Excel 文件的全部工作表。

    返回 (ExcelFileInfo, {工作表名: DataFrame})。
    """
    if not os.path.isfile(file_path):
        raise DataImportError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式文件。")
    engine = "openpyxl" if ext == ".xlsx" else "xlrd"
    sheets = {}
    sheet_names = []
    try:
        with pd.ExcelFile(file_path, engine=engine) as workbook:
            for raw_name in workbook.sheet_names:
                frame = workbook.parse(raw_name)
                frame.columns = [str(c) for c in frame.columns]
                name = str(raw_name)
                sheet_names.append(name)
                sheets[name] = frame
    except ImportError as exc:
        raise DataImportError(f"缺少读取该格式所需的依赖库：{exc}")
    except Exception as exc:
        raise DataImportError(f"无法读取文件，请确认文件未损坏：{exc}")
    if not sheets:
        raise DataImportError("文件中没有任何工作表。")
    info = ExcelFileInfo(
        filePath=os.path.abspath(file_path),
        fileName=os.path.basename(file_path),
        format=ext.lstrip("."),
        worksheetCount=len(sheets),
        sheetNames=sheet_names,
    )
    return info, sheets


def list_worksheets(sheets):
    """返回工作表的名称、行数（不含表头）与列数信息。"""
    return [WorksheetInfo(name, len(df), df.shape[1]) for name, df in sheets.items()]


def infer_data_type(series):
    """推断字段数据类型：数值型 / 文本型 / 日期型。"""
    if ptypes.is_bool_dtype(series):
        return DATA_TEXT
    if ptypes.is_numeric_dtype(series):
        return DATA_NUMERIC
    if ptypes.is_datetime64_any_dtype(series):
        return DATA_DATE
    non_null = series.dropna()
    if non_null.empty:
        return DATA_TEXT
    sample = non_null.astype(str).head(200)
    numeric_like = sample.str.fullmatch(r"[-+]?\d+(\.\d+)?")
    if numeric_like.all():
        return DATA_TEXT
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATA_DATE
    return DATA_TEXT


def parse_metadata(df):
    """解析每个字段的名称、数据类型、缺失比例、唯一值个数与分类属性。"""
    result = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        distinct = int(series.nunique(dropna=True))
        missing = float(series.isna().mean()) if total else 0.0
        is_categorical = data_type == DATA_NUMERIC and distinct <= CATEGORY_THRESHOLD
        result.append(FieldInfo(
            name=str(column),
            dataType=data_type,
            missingProportion=round(missing, 6),
            distinctValueCount=distinct,
            isCategorical=is_categorical,
        ))
    return result


def preview_data(df, n=10):
    """返回前 n 行数据预览。"""
    if n < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
