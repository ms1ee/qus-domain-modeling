"""数据导入与元数据解析模块：读取 Excel 工作簿、识别工作表、解析字段类型与缺失率。"""
import os
import warnings
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """数据导入失败时抛出的异常（消息为中文）。"""


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int
    is_selected: bool = False


@dataclass
class DataFile:
    file_path: str
    file_format: str
    imported_at: datetime
    worksheet_count: int
    worksheets: list = field(default_factory=list)
    data: dict = field(default_factory=dict)


def open_workbook(file_path):
    """读取 Excel 文件中的全部工作表，返回 DataFile。"""
    if not os.path.isfile(file_path):
        raise DataImportError("文件不存在，请检查路径。")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        sheets = pd.read_excel(file_path, sheet_name=None)
    except ImportError:
        raise DataImportError("读取该格式需要额外依赖（.xls 文件需要 xlrd 库，可转换为 .xlsx 后再导入）。")
    except Exception as exc:
        raise DataImportError(f"文件读取失败：{exc}")
    if not sheets:
        raise DataImportError("文件中没有任何工作表。")
    worksheets = [
        Worksheet(name=str(name), row_count=len(df), column_count=df.shape[1])
        for name, df in sheets.items()
    ]
    data = {str(name): df for name, df in sheets.items()}
    return DataFile(
        file_path=file_path,
        file_format=ext[1:],
        imported_at=datetime.now(),
        worksheet_count=len(worksheets),
        worksheets=worksheets,
        data=data,
    )


def select_worksheets(data_file, names):
    """标记所选工作表并返回其数据副本字典。"""
    for ws in data_file.worksheets:
        ws.is_selected = ws.name in names
    selected = {}
    for name in names:
        if name not in data_file.data:
            raise DataImportError(f"工作表 '{name}' 不存在。")
        selected[name] = data_file.data[name].copy()
    return selected


def infer_field_type(series):
    """推断字段类型：numerical（数值型）/ categorical（分类型）/ date（日期型）。"""
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if non_null.map(lambda v: isinstance(v, datetime)).all():
        return "date"
    numeric_ratio = float(pd.to_numeric(non_null, errors="coerce").notna().mean())
    if numeric_ratio >= 0.95:
        return "numerical"
    text = non_null.astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(text, errors="coerce")
    if parsed.notna().mean() >= 0.9 and text.str.contains(r"[-/年.]", regex=True).mean() >= 0.9:
        return "date"
    return "categorical"


def build_field_metadata(df):
    """返回每个字段的元数据列表：name、data_type、data_type_label、missing_rate。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        data_type = infer_field_type(series)
        missing = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "name": str(column),
            "data_type": data_type,
            "data_type_label": TYPE_LABELS[data_type],
            "missing_rate": round(missing, 4),
        })
    return rows


def preview_data(df, n):
    """返回前 n 行数据。"""
    return df.head(n)
