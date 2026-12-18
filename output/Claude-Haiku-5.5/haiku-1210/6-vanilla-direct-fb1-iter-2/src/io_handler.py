"""Excel 数据导入与元数据解析模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path):
    """校验 Excel 文件路径与格式。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径是否正确。")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """返回 Excel 文件中的所有工作表名称列表。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库。") from exc


def load_sheet(path, sheet_name):
    """读取单个工作表。"""
    validate_excel_path(path)
    return pd.read_excel(path, sheet_name=sheet_name)


def load_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    return {name: pd.read_excel(path, sheet_name=name) for name in sheet_names}


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"

    non_null = series.dropna()
    if non_null.empty:
        return "分类型"

    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        numeric_parsed = pd.to_numeric(sample, errors="coerce")
        if numeric_parsed.notna().all():
            return "数值型"
        try:
            date_parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError):
            date_parsed = None
    if date_parsed is not None and date_parsed.notna().all():
        return "日期型"
    return "分类型"


def build_metadata(df):
    """生成元数据表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(df[column]),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview_data(df, n=10):
    """返回前 N 行数据预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
