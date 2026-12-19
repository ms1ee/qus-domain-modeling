"""数据导入与元数据解析模块：读取 Excel 工作表、解析字段类型与缺失率、数据预览。"""
import os
import warnings
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10


@dataclass
class DataFile:
    file_path: str
    file_format: str
    sheet_count: int
    imported_at: datetime


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class FieldMeta:
    name: str
    data_type: str      # numerical / categorical / date
    missing_rate: float


def check_file_path(path):
    """校验文件存在且格式受支持，返回小写扩展名。"""
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return ext


def list_sheet_names(path):
    """识别 Excel 文件中的全部工作表名称。"""
    check_file_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）。") from exc


def import_excel(path, sheet_names=None):
    """导入指定工作表（为空则导入全部）。返回 (DataFile, {工作表名: DataFrame})。"""
    ext = check_file_path(path)
    all_names = list_sheet_names(path)
    targets = list(sheet_names) if sheet_names else list(all_names)
    unknown = [n for n in targets if n not in all_names]
    if unknown:
        raise ValueError(f"工作表不存在：{'、'.join(unknown)}")
    sheets = {}
    for name in targets:
        sheets[name] = pd.read_excel(path, sheet_name=name)
    data_file = DataFile(
        file_path=os.path.abspath(path),
        file_format=ext.lstrip("."),
        sheet_count=len(all_names),
        imported_at=datetime.now(),
    )
    return data_file, sheets


def infer_data_type(series):
    """推断字段类型：numerical（数值）、categorical（分类）、date（日期）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(200)
    if pd.to_numeric(sample, errors="coerce").notna().mean() >= 0.95:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_field_metadata(df):
    """返回每个字段的名称、数据类型与缺失率。"""
    metas = []
    total = len(df)
    for col in df.columns:
        missing_rate = float(df[col].isna().mean()) if total else 0.0
        metas.append(FieldMeta(name=str(col), data_type=infer_data_type(df[col]),
                               missing_rate=round(missing_rate, 4)))
    return metas


def build_worksheet(name, df):
    """构建工作表信息对象。"""
    return Worksheet(name=name, row_count=len(df), column_count=df.shape[1])


def preview_data(df, rows=DEFAULT_PREVIEW_ROWS):
    """返回前 N 行数据预览。"""
    return df.head(rows)
