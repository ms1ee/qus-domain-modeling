"""Excel 数据导入、字段类型识别与元信息解析。"""
import os
import warnings
from typing import Dict, List, Sequence

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.9
# 分类字段判定：数值字段的不同取值个数少于 10 个（即不超过 9 个）时为分类字段；
# 取值个数达到 10 个及以上时按数值字段统计。
CATEGORICAL_MAX_DISTINCT = 9
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


class DataLoadError(Exception):
    """数据导入错误。"""


def check_excel_file(path: str) -> str:
    """校验文件存在且格式受支持，返回小写扩展名。"""
    if not path or not os.path.isfile(path):
        raise DataLoadError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("不支持的文件格式，仅支持 .xlsx / .xls 文件。")
    return ext


def _engine_for(ext: str) -> str:
    return "openpyxl" if ext == ".xlsx" else "xlrd"


def list_sheet_names(path: str) -> List[str]:
    """自动识别工作簿中的全部工作表名称。"""
    ext = check_excel_file(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(ext)) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise DataLoadError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise DataLoadError(f"无法读取工作簿：{exc}") from exc


def read_sheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    ext = check_excel_file(path)
    names = list(sheet_names)
    if not names:
        raise DataLoadError("未选择任何工作表。")
    try:
        raw = pd.read_excel(path, sheet_name=names, engine=_engine_for(ext))
    except ImportError as exc:
        raise DataLoadError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise DataLoadError(f"读取工作表失败：{exc}") from exc
    result = {}
    for name in names:
        df = raw[name].copy()
        df.columns = [str(col) for col in df.columns]
        result[name] = df
    return result


def to_numeric_series(series: pd.Series) -> pd.Series:
    """将序列转换为浮点数序列，无法转换的值变为 NaN。"""
    if ptypes.is_bool_dtype(series):
        return series.astype(float)
    if ptypes.is_numeric_dtype(series):
        return series.astype(float)
    return pd.to_numeric(series, errors="coerce")


def is_numeric_field(series: pd.Series) -> bool:
    """判断字段是否为数值字段（非布尔、非日期，且大部分可转为数值）。"""
    if ptypes.is_bool_dtype(series):
        return False
    if ptypes.is_numeric_dtype(series):
        return True
    if ptypes.is_datetime64_any_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().mean() >= DATE_PARSE_THRESHOLD)


def infer_data_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值）/ date（日期）/ text（文本）。"""
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    if is_numeric_field(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty or ptypes.is_bool_dtype(non_null):
        return "text"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "date"
    return "text"


def is_categorical_field(series: pd.Series) -> bool:
    """数值字段且不同取值个数少于 10 个时为分类字段；文本字段不视为分类字段。"""
    if infer_data_type(series) != "numerical":
        return False
    return int(to_numeric_series(series).dropna().nunique()) <= CATEGORICAL_MAX_DISTINCT


def build_field_metadata(df: pd.DataFrame) -> List[dict]:
    """解析字段元信息：字段名、数据类型、是否分类、缺失比例。"""
    rows = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        rows.append({
            "name": col,
            "dataType": infer_data_type(series),
            "isCategorical": is_categorical_field(series),
            "missingRatio": float(series.isna().sum() / total) if total else 0.0,
        })
    return rows
