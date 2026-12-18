"""Excel 数据导入、工作表识别、字段元数据解析与数据预览。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DTYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """数据导入相关错误。"""


def validate_excel_file(path):
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """返回 Excel 文件中的所有工作表名称。"""
    validate_excel_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件需要额外依赖（.xls 需要安装 xlrd）。") from exc
    except Exception as exc:
        raise DataImportError(f"无法解析Excel文件: {exc}") from exc


def read_worksheet(path, sheet_name):
    """读取指定工作表为 DataFrame，字段名统一转为字符串。"""
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise DataImportError("读取该文件需要额外依赖（.xls 需要安装 xlrd）。") from exc
    except Exception as exc:
        raise DataImportError(f"读取工作表“{sheet_name}”失败: {exc}") from exc
    df.columns = [str(c).strip() for c in df.columns]
    if len(df.columns) == 0:
        raise DataImportError(f"工作表“{sheet_name}”为空。")
    return df


def read_worksheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: read_worksheet(path, name) for name in sheet_names}


def classify_dtype(series):
    """判断字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(50).astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except Exception:
            return "categorical"
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def build_metadata(df):
    """解析字段元数据：字段名、数据类型、缺失率。"""
    total = len(df)
    metadata = []
    for column in df.columns:
        series = df[column]
        missing_rate = float(series.isna().mean()) if total else 0.0
        metadata.append({
            "name": column,
            "dataType": classify_dtype(series),
            "missingRate": missing_rate,
        })
    return metadata


def preview_rows(df, n):
    """返回前 n 行数据用于预览。"""
    return df.head(n)
