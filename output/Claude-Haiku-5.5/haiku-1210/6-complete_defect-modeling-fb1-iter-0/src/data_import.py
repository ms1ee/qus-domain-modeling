"""数据导入与元数据解析模块。"""

from __future__ import annotations

import datetime as dt
import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"
DATA_TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}

_DATE_HINT_CHARS = ("-", "/", ":", ".", "年")


class DataImportError(Exception):
    """数据导入相关错误，消息为中文提示。"""


@dataclass
class Workbook:
    file_path: str
    file_format: str
    sheet_count: int
    sheet_names: list = field(default_factory=list)


@dataclass
class MetadataReport:
    sheet_name: str
    row_count: int
    column_count: int
    fields: list
    total_missing_ratio: float
    generated_at: dt.datetime


def _normalize_path(file_path) -> str:
    if not isinstance(file_path, str) or not file_path.strip():
        raise DataImportError("文件路径不能为空。")
    path = file_path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx / .xls 格式的文件。")
    return os.path.abspath(path)


def open_workbook(file_path: str) -> Workbook:
    """打开 Excel 文件并识别工作表数量与名称（不读取数据）。"""
    path = _normalize_path(file_path)
    ext = os.path.splitext(path)[1].lower()
    try:
        with pd.ExcelFile(path) as xl:
            names = list(xl.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少解析组件（.xls 需要 xlrd），请另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise DataImportError(f"无法打开 Excel 文件：{exc}") from exc
    if not names:
        raise DataImportError("该文件不包含任何工作表。")
    return Workbook(file_path=path, file_format=ext.lstrip("."), sheet_count=len(names), sheet_names=names)


def load_worksheets(workbook: Workbook, sheet_names) -> dict:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    if not sheet_names:
        raise DataImportError("请至少选择一个工作表。")
    invalid = [n for n in sheet_names if n not in workbook.sheet_names]
    if invalid:
        raise DataImportError("工作表不存在：" + "、".join(str(n) for n in invalid))
    try:
        data = pd.read_excel(workbook.file_path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise DataImportError("读取工作表缺少解析组件（.xls 需要 xlrd），请另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in sheet_names}


def detect_data_type(series: pd.Series) -> str:
    """识别字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.head(200)
    if all(isinstance(v, (dt.date, dt.datetime, pd.Timestamp)) for v in sample):
        return DATE
    texts = sample.map(lambda v: str(v).strip())
    hinted = texts.map(
        lambda t: any(c in t for c in _DATE_HINT_CHARS) and any(ch.isdigit() for ch in t)
    )
    if not hinted.all():
        return CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(texts, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE
    return CATEGORICAL


def build_field_metadata(df: pd.DataFrame) -> list:
    """生成字段元数据：字段名、数据类型、缺失比例。"""
    rows = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        dtype = detect_data_type(series)
        missing = float(series.isna().sum() / total) if total else 0.0
        rows.append({
            "name": str(col),
            "dataType": dtype,
            "dataTypeLabel": DATA_TYPE_LABELS[dtype],
            "missingRatio": missing,
        })
    return rows


def build_metadata_report(sheet_name: str, df: pd.DataFrame) -> MetadataReport:
    fields = build_field_metadata(df)
    total_missing = float(df.isna().values.mean()) if df.size else 0.0
    return MetadataReport(
        sheet_name=sheet_name,
        row_count=int(df.shape[0]),
        column_count=int(df.shape[1]),
        fields=fields,
        total_missing_ratio=total_missing,
        generated_at=dt.datetime.now(),
    )


def preview_rows(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """返回前 N 行数据预览。"""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
