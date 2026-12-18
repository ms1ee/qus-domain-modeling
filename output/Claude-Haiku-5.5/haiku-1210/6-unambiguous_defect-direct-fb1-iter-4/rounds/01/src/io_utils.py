"""Excel 数据导入、工作表识别与数据元信息解析。"""
import datetime as _dt
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
FIELD_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """数据导入相关错误。"""


def validate_excel_file(path):
    """校验文件存在且扩展名受支持。"""
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def _wrap_read_error(exc):
    if isinstance(exc, ImportError):
        return DataImportError(f"读取该文件缺少依赖库（.xls 需要 xlrd 库）：{exc}")
    return DataImportError(f"无法读取Excel文件：{exc}")


def list_sheets(path):
    """返回工作簿中所有工作表名称列表。"""
    validate_excel_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except Exception as exc:
        raise _wrap_read_error(exc) from exc


def read_sheet(path, sheet_name):
    """读取单个工作表为 DataFrame。"""
    validate_excel_file(path)
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except Exception as exc:
        raise _wrap_read_error(exc) from exc


def read_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: read_sheet(path, name) for name in sheet_names}


def detect_field_type(series):
    """识别字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "categorical"
    if values.map(lambda v: isinstance(v, (_dt.date, pd.Timestamp))).all():
        return "date"
    sample = values.astype(str).head(100)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    pure_number = sample.str.fullmatch(r"\s*-?\d+(\.\d+)?\s*")
    if parsed.notna().mean() >= 0.9 and not pure_number.all():
        return "date"
    return "categorical"


def metadata_table(df):
    """生成数据元信息表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": FIELD_TYPE_LABELS[detect_field_type(df[col])],
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview_data(df, n=10):
    """返回前 n 行数据。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
