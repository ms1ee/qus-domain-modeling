"""Excel 数据导入与元数据解析模块。"""
import os
import warnings
from dataclasses import dataclass

import pandas as pd
from pandas.api.types import (
    is_bool_dtype,
    is_datetime64_any_dtype,
    is_numeric_dtype,
)

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值"
TYPE_TEXT = "文本"
TYPE_DATE = "日期"
CATEGORY_THRESHOLD = 10
DATE_PARSE_RATIO = 0.9


@dataclass
class FieldMetadata:
    name: str
    data_type: str
    distinct_count: int
    missing_ratio: float
    is_categorical: bool


def validate_file_path(path: str) -> str | None:
    """校验文件路径，合法返回 None，否则返回中文错误信息。"""
    if not path:
        return "文件路径不能为空。"
    if not os.path.isfile(path):
        return "文件不存在，请检查路径。"
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        return "仅支持 .xlsx 或 .xls 格式的文件。"
    return None


def list_sheets(path: str) -> list[str]:
    """返回工作簿中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as excel:
            return list(excel.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库。") from exc


def read_sheet(path: str, sheet_name: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet_name)


def read_sheets(path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    return {name: read_sheet(path, name) for name in sheet_names}


def infer_data_type(series: pd.Series) -> str:
    """判断字段为数值、日期或文本类型。文本字段不作为分类字段。"""
    if is_bool_dtype(series):
        return TYPE_TEXT
    if is_datetime64_any_dtype(series):
        return TYPE_DATE
    if is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_TEXT
    as_text = non_null.astype(str)
    numeric_like = pd.to_numeric(as_text, errors="coerce")
    if numeric_like.notna().mean() > 0.5:
        return TYPE_TEXT
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_RATIO:
        return TYPE_DATE
    return TYPE_TEXT


def build_metadata(df: pd.DataFrame) -> list[FieldMetadata]:
    """解析每个字段的元数据。"""
    total = len(df)
    metadata = []
    for column in df.columns:
        series = df[column]
        data_type = infer_data_type(series)
        missing_ratio = float(series.isna().mean()) if total else 0.0
        distinct = int(series.nunique(dropna=True))
        is_categorical = data_type == TYPE_NUMERIC and distinct <= CATEGORY_THRESHOLD
        metadata.append(FieldMetadata(str(column), data_type, distinct,
                                      missing_ratio, is_categorical))
    return metadata


def missing_record_stats(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    ratio = with_missing / total if total else 0.0
    return {"total": total, "with_missing": with_missing, "ratio": ratio}
