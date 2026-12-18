"""数据导入与元数据解析模块。"""

import os
import warnings
from typing import Any, Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numeric": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """数据导入相关错误，消息为中文。"""


def validate_excel_path(path: str) -> None:
    """检查文件是否存在且为支持的 Excel 格式。"""
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")


def list_sheet_names(path: str) -> List[str]:
    """返回 Excel 文件中的全部工作表名称。"""
    validate_excel_path(path)
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise DataImportError(
            "读取该文件缺少必要组件（.xls 需要 xlrd 库），请将文件另存为 .xlsx 后重试。"
        ) from exc
    except Exception as exc:
        raise DataImportError(f"无法打开文件：{exc}") from exc
    try:
        return list(excel.sheet_names)
    finally:
        excel.close()


def load_worksheet(path: str, sheet_name: str) -> pd.DataFrame:
    """读取单个工作表。"""
    validate_excel_path(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少必要组件（.xls 需要 xlrd 库）。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表“{sheet_name}”失败：{exc}") from exc


def load_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_worksheet(path, name) for name in sheet_names}


def detect_field_type(series: pd.Series) -> str:
    """判断字段类型：numeric（数值型）、date（日期型）或 categorical（分类型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(200)
    numeric_like = sample.str.fullmatch(r"[-+]?\d+(\.\d+)?")
    if numeric_like.any():
        return "categorical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def build_field_metadata(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """生成字段元数据：字段名、数据类型、缺失数量与缺失比例。"""
    total = len(df)
    metadata = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        dtype = detect_field_type(series)
        metadata.append({
            "name": col,
            "data_type": dtype,
            "type_label": TYPE_LABELS[dtype],
            "missing_count": missing,
            "missing_rate": (missing / total) if total else 0.0,
        })
    return metadata
