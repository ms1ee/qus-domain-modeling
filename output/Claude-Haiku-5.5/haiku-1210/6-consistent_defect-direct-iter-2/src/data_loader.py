"""数据导入、字段类型识别与元数据解析模块。"""
from __future__ import annotations

import datetime as _dt
import os
import warnings
from typing import Dict, List, Sequence

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
CATEGORICAL_MAX_DISTINCT = 10  # 唯一值数量不超过该值的数值字段视为分类字段

NUMERICAL = "numerical"
TEXT = "text"
DATE = "date"
TYPE_LABELS = {NUMERICAL: "数值型", TEXT: "文本型", DATE: "日期型"}

_IMPORT_HINT = "读取该 Excel 文件所需的依赖缺失（.xls 格式需要 xlrd 库），请将文件另存为 .xlsx 格式后重试。"


def validate_excel_path(path: str) -> str:
    if not path:
        raise ValueError("文件路径不能为空。")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    return path


def list_sheet_names(path: str) -> List[str]:
    """返回 Excel 文件中的全部工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError(_IMPORT_HINT) from exc


def load_sheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    names = list(sheet_names)
    if not names:
        raise ValueError("请至少选择一个工作表。")
    try:
        frames = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ImportError(_IMPORT_HINT) from exc
    return {name: frames[name] for name in names}


def _looks_like_date_strings(non_null: pd.Series) -> bool:
    texts = non_null.astype(str).str.strip()
    if not texts.str.contains(r"[-/.:]|T", regex=True).all():
        return False
    if pd.to_numeric(texts, errors="coerce").notna().any():
        return False  # 纯数字字符串视为文本
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(texts, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().all())


def detect_field_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值型）、date（日期型）、text（文本型）。"""
    if ptypes.is_bool_dtype(series):
        return TEXT
    if ptypes.is_numeric_dtype(series):
        return NUMERICAL
    if ptypes.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return TEXT
    if all(isinstance(v, _dt.date) for v in non_null):
        return DATE
    if all(isinstance(v, str) for v in non_null) and _looks_like_date_strings(non_null):
        return DATE
    return TEXT


def is_categorical_field(series: pd.Series) -> bool:
    """数值字段中唯一值数量不超过阈值的视为分类字段；文本字段不视为分类字段。"""
    return (detect_field_type(series) == NUMERICAL
            and int(series.nunique(dropna=True)) <= CATEGORICAL_MAX_DISTINCT)


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段名、数据类型、缺失比例等元数据。"""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        field_type = detect_field_type(series)
        missing_ratio = float(series.isna().mean()) if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[field_type],
            "缺失比例": f"{missing_ratio:.2%}",
            "唯一值数量": int(series.nunique(dropna=True)),
            "分类字段": "是" if is_categorical_field(series) else "否",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例", "唯一值数量", "分类字段"])


def preview(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """返回前 rows 行数据预览。"""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
