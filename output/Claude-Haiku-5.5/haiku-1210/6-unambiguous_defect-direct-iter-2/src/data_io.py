"""Excel 导入、工作表识别、元信息解析与数据预览。"""

import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
_NUMERIC_TEXT = re.compile(r"^[+-]?\d+(\.\d+)?$")


def check_excel_file(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """返回工作簿中所有工作表名称。"""
    check_excel_file(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取工作簿：{exc}") from exc


def _unique_columns(columns):
    seen = {}
    result = []
    for name in columns:
        text = str(name).strip()
        if text in seen:
            seen[text] += 1
            text = f"{text}_{seen[text]}"
        else:
            seen[text] = 1
        result.append(text)
    return result


def load_sheet(path, sheet_name):
    """读取单个工作表，去除全空行列并规范列名。"""
    check_excel_file(path)
    df = pd.read_excel(path, sheet_name=sheet_name)
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = _unique_columns(df.columns)
    return df.reset_index(drop=True)


def load_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_sheet(path, name) for name in sheet_names}


def infer_column_type(series):
    """判断字段类型：数值型 / 日期型 / 分类型。"""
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
    if all(_NUMERIC_TEXT.match(value.strip()) for value in sample):
        return "分类型"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(sample, errors="raise")
        return "日期型"
    except (ValueError, TypeError, OverflowError):
        return "分类型"


def get_metadata(df):
    """返回每个字段的元信息列表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": column,
            "数据类型": infer_column_type(df[column]),
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return rows


def preview(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)
