"""Excel 数据读取、工作表识别、字段类型推断与元信息解析。"""
import os
import warnings

import pandas as pd
from pandas.api.types import (is_bool_dtype, is_datetime64_any_dtype,
                              is_numeric_dtype)

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值"
TYPE_CATEGORICAL = "分类"
TYPE_DATE = "日期"


def _engine_for(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    return "openpyxl" if ext == ".xlsx" else "xlrd"


def list_sheet_names(path):
    """返回 Excel 文件中所有工作表名称。"""
    engine = _engine_for(path)
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境不可用，请另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("文件中未发现任何工作表。")
    return names


def load_sheet(path, sheet_name):
    """读取单个工作表为 DataFrame。"""
    engine = _engine_for(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name, engine=engine)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境不可用，请另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表“{sheet_name}”失败：{exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    return df


def load_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_sheet(path, name) for name in sheet_names}


def infer_field_type(series):
    """推断字段类型：数值 / 分类 / 日期。"""
    if is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if is_datetime64_any_dtype(series):
        return TYPE_DATE
    if is_numeric_dtype(series):
        return TYPE_NUMERIC
    values = series.dropna()
    if values.empty:
        return TYPE_CATEGORICAL
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().all():
        return TYPE_NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def metadata(df):
    """生成数据元信息表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": infer_field_type(df[col]),
            "缺失数量": missing,
            "缺失比例": missing / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)
