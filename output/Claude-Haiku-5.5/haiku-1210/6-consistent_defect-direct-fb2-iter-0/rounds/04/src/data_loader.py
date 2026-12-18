"""Excel 文件读取、工作表识别与数据元数据解析模块。"""

import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERICAL = "numerical"
DATE = "date"
TEXT = "text"

TYPE_LABELS = {NUMERICAL: "数值型", DATE: "日期型", TEXT: "文本型"}


def validate_file(file_path):
    """校验文件存在且为受支持的 Excel 格式，通过则返回路径。"""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return file_path


def _dependency_error(exc):
    return ImportError(
        "读取该 Excel 文件所需的解析库不可用（.xls 文件需要 xlrd 库），请安装后重试：" + str(exc)
    )


def list_sheets(file_path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    validate_file(file_path)
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise _dependency_error(exc) from exc


def read_sheet(file_path, sheet_name):
    """读取单个工作表为 DataFrame。"""
    validate_file(file_path)
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise _dependency_error(exc) from exc


def read_sheets(file_path, sheet_names=None):
    """批量读取工作表，返回 {工作表名: DataFrame}（保持顺序）。"""
    names = list(sheet_names) if sheet_names else list_sheets(file_path)
    if not names:
        raise ValueError("文件中没有可读取的工作表")
    return {name: read_sheet(file_path, name) for name in names}


def infer_column_type(series):
    """推断字段类型：数值型 / 日期型 / 文本型。"""
    if ptypes.is_bool_dtype(series):
        return TEXT
    if ptypes.is_numeric_dtype(series):
        return NUMERICAL
    if ptypes.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return TEXT
    try:
        numeric = pd.to_numeric(non_null, errors="coerce")
        if numeric.notna().mean() >= 0.95:
            return NUMERICAL
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
        if parsed.notna().mean() >= 0.8:
            return DATE
    except (TypeError, ValueError):
        pass
    return TEXT


def to_numeric_series(series):
    """将字段转换为 float 类型数值序列，无法转换的值变为 NaN。"""
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        return series.astype(float)
    return pd.to_numeric(series, errors="coerce").astype(float)


def get_metadata(df):
    """生成数据元数据表：字段名、数据类型、缺失数与缺失比例等。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "原始类型": str(series.dtype),
            "非空记录数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def preview_data(df, n=10):
    """返回前 n 行数据用于预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
