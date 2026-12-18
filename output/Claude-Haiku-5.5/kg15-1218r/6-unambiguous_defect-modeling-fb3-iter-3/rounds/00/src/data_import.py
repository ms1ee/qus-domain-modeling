"""数据导入与元数据解析模块。"""
import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERICAL = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"
DEFAULT_PREVIEW_ROWS = 10
NUMERIC_DETECTION_THRESHOLD = 0.95
DATE_DETECTION_THRESHOLD = 0.9


@dataclass
class Workbook:
    """Excel 工作簿：文件路径、格式及工作表名称列表。"""
    file_path: str
    format: str
    sheet_names: list = field(default_factory=list)

    @property
    def sheet_count(self):
        return len(self.sheet_names)


def open_workbook(file_path):
    """打开工作簿并识别工作表数量与名称。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path) as excel:
            sheet_names = [str(name) for name in excel.sheet_names]
    except ImportError as exc:
        raise ValueError("当前环境无法解析该 Excel 文件，请将其另存为 .xlsx 格式后重试。") from exc
    if not sheet_names:
        raise ValueError("该工作簿中没有任何工作表。")
    return Workbook(os.path.abspath(file_path), ext.lstrip("."), sheet_names)


def read_sheet(file_path, sheet_name):
    """读取单个工作表，去除全空行与全空列。"""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df.reset_index(drop=True)


def read_sheets(file_path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    result = {}
    for name in sheet_names:
        result[name] = read_sheet(file_path, name)
    return result


def infer_data_type(series):
    """识别字段类型：数值型、日期型或分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    values = series.dropna()
    if values.empty:
        return CATEGORICAL
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().mean() >= NUMERIC_DETECTION_THRESHOLD:
        return NUMERICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_DETECTION_THRESHOLD:
        return DATE
    return CATEGORICAL


def get_columns_by_type(df, data_type):
    """返回指定类型的字段名列表。"""
    return [str(c) for c in df.columns if infer_data_type(df[c]) == data_type]


def build_field_metadata(df):
    """生成字段元信息：字段名、数据类型、缺失比例。"""
    total = len(df)
    metadata = []
    for col in df.columns:
        series = df[col]
        missing_ratio = float(series.isna().mean()) if total else 0.0
        metadata.append({
            "name": str(col),
            "dataType": infer_data_type(series),
            "missingRatio": missing_ratio,
        })
    return metadata


def preview(df, n=DEFAULT_PREVIEW_ROWS):
    """返回前 n 行数据。"""
    return df.head(n)
