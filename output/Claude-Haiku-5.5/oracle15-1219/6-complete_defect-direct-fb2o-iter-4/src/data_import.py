"""Excel import and data metadata parsing."""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def list_sheet_names(path):
    """Return the names of all worksheets in an Excel file."""
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx / .xls 格式文件。")
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError:
        raise ValueError("读取该 Excel 文件所需的依赖不可用，请将文件另存为 .xlsx 后重试。")
    except Exception as e:
        raise ValueError(f"无法读取 Excel 文件：{e}")


def load_sheets(path, sheet_names):
    """Load the given worksheets. Returns dict: sheet name -> DataFrame."""
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except ImportError:
            raise ValueError("读取该 Excel 文件所需的依赖不可用，请将文件另存为 .xlsx 后重试。")
        except Exception as e:
            raise ValueError(f"读取工作表 '{name}' 失败：{e}")
    return result


def infer_column_type(series):
    """Classify a column as 数值型 / 分类型 / 日期型."""
    if ptypes.is_bool_dtype(series):
        return "分类型"
    if ptypes.is_numeric_dtype(series):
        return "数值型"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.head(200).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def get_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "缺失数量": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例(%)"])


def preview_data(df, n=5):
    """Return the first n rows of the data."""
    if n < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
