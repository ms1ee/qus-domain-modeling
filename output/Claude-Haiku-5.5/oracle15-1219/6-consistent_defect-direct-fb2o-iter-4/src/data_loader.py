"""Excel 数据导入与元数据解析。"""
import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.9
METADATA_COLUMNS = ["字段名", "数据类型", "缺失数量", "缺失比例"]


class DataLoadError(Exception):
    """数据导入相关错误，消息为中文。"""


def validate_excel_path(path):
    """校验文件存在且扩展名受支持。"""
    if not path or not os.path.isfile(path):
        raise DataLoadError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataLoadError(
            "读取 .xls 文件需要 xlrd 库（当前环境不可用），请将文件另存为 .xlsx 格式后再导入。"
        ) from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取 Excel 文件：{exc}") from exc


def load_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    available = list_sheets(path)
    if not sheet_names:
        raise DataLoadError("请至少选择一个工作表。")
    datasets = {}
    for name in sheet_names:
        if name not in available:
            raise DataLoadError(f"工作表不存在：{name}")
        try:
            datasets[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise DataLoadError("读取该文件需要额外的解析库，请将文件另存为 .xlsx 格式。") from exc
        except Exception as exc:
            raise DataLoadError(f"读取工作表 “{name}” 失败：{exc}") from exc
    return datasets


def classify_field(series):
    """判断字段数据类型：数值型 / 日期型 / 文本型。"""
    if is_bool_dtype(series):
        return "文本型"
    if is_numeric_dtype(series):
        return "数值型"
    if is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "文本型"
    sample = non_null.astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "日期型"
    return "文本型"


def get_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失数量、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": classify_field(df[column]),
            "缺失数量": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=METADATA_COLUMNS)


def preview_data(df, n=10):
    """返回前 n 行数据（默认 10 行）。"""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
