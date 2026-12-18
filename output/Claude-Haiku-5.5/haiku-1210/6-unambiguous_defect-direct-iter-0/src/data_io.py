"""数据导入与元数据解析模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"
DATE_SAMPLE_THRESHOLD = 0.9
NUMERIC_SAMPLE_THRESHOLD = 0.95
SAMPLE_SIZE = 500


def check_extension(path):
    """校验文件扩展名是否受支持。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件")


def list_sheet_names(path):
    """返回工作簿中所有工作表名称。"""
    check_extension(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取工作簿所需的依赖缺失（读取 .xls 需要 xlrd 库）") from exc


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    check_extension(path)
    sheets = {}
    with pd.ExcelFile(path) as xls:
        for name in sheet_names:
            sheets[name] = pd.read_excel(xls, sheet_name=name)
    return sheets


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC_TYPE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL_TYPE
    sample = non_null.head(SAMPLE_SIZE)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= NUMERIC_SAMPLE_THRESHOLD:
        return NUMERIC_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_SAMPLE_THRESHOLD:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def build_metadata(df):
    """生成元数据表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(df[col]),
            "缺失数量": missing,
            "缺失比例": f"{ratio:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview_data(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)
