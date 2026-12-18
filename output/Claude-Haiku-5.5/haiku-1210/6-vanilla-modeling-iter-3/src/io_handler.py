"""Excel 工作簿读取、元数据解析与数据预览模块。"""
import os
import warnings
from dataclasses import dataclass

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class Workbook:
    """对应领域模型 Workbook。"""

    def __init__(self, file_name, file_path, file_format, sheet_names):
        self.file_name = file_name
        self.file_path = file_path
        self.format = file_format
        self.sheet_names = list(sheet_names)
        self.sheet_count = len(self.sheet_names)


@dataclass
class Worksheet:
    """对应领域模型 Worksheet。"""
    name: str
    row_count: int
    column_count: int
    is_selected: bool = False


@dataclass
class Field:
    """对应领域模型 Field。"""
    name: str
    data_type: str
    missing_rate: float


def open_workbook(file_path):
    """打开 Excel 工作簿并识别工作表数量与名称。"""
    path = os.path.abspath(file_path.strip())
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(path) as xl:
            names = list(xl.sheet_names)
    except ImportError as e:
        raise ValueError("读取该文件缺少依赖库（.xls 格式需要 xlrd 库）。") from e
    except Exception as e:
        raise ValueError(f"无法打开文件: {e}") from e
    if not names:
        raise ValueError("该工作簿中没有任何工作表。")
    return Workbook(os.path.basename(path), path, ext.lstrip(".").upper(), names)


def load_worksheet(workbook, sheet_name):
    """读取指定工作表为 DataFrame。"""
    if sheet_name not in workbook.sheet_names:
        raise ValueError(f"工作表 '{sheet_name}' 不存在。")
    return pd.read_excel(workbook.file_path, sheet_name=sheet_name)


def load_worksheets(workbook, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_worksheet(workbook, name) for name in sheet_names}


def get_worksheet_info(name, df):
    return Worksheet(name=name, row_count=len(df), column_count=df.shape[1], is_selected=True)


def detect_data_type(series):
    """识别字段类型：数值 / 分类 / 日期。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    sample = series.dropna()
    if sample.empty:
        return "分类"
    sample = sample.head(50).astype(str)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().all():
            return "日期"
    except (ValueError, TypeError):
        pass
    return "分类"


def describe_fields(df):
    """解析并返回每个字段的名称、数据类型与缺失率。"""
    total = len(df)
    fields = []
    for col in df.columns:
        series = df[col]
        rate = float(series.isna().sum() / total) if total else 0.0
        fields.append(Field(name=str(col), data_type=detect_data_type(series), missing_rate=rate))
    return fields


def preview_data(df, rows=10):
    """返回前 N 行数据。"""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
