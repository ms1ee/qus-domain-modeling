"""数据导入、工作表识别与元数据解析模块。"""
import os
import warnings
from datetime import datetime

import pandas as pd

from models import DataFile

SUPPORTED_EXTENSIONS = {".xlsx": "xlsx", ".xls": "xls"}
CATEGORY_MAX_DISTINCT = 10
KIND_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


def validate_excel_path(file_path: str) -> str:
    """校验文件路径与格式，返回格式标识 xlsx / xls。"""
    if not file_path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(file_path):
        raise ValueError(f"文件不存在：{file_path}")
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return SUPPORTED_EXTENSIONS[extension]


def open_data_file(file_path: str) -> DataFile:
    """创建数据文件对象。"""
    file_format = validate_excel_path(file_path)
    return DataFile(
        file_path=os.path.abspath(file_path),
        file_name=os.path.basename(file_path),
        file_format=file_format,
        imported_at=datetime.now(),
    )


def get_sheet_names(file_path: str) -> list:
    """识别Excel文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(file_path: str, sheet_names: list) -> dict:
    """批量读取指定工作表，返回 {工作表名: DataFrame}。"""
    try:
        with pd.ExcelFile(file_path) as workbook:
            return {name: workbook.parse(name) for name in sheet_names}
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc


def is_blank_value(value) -> bool:
    """判断单个值是否为缺失（NaN/None/空白字符串）。"""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def is_blank_series(series: pd.Series) -> pd.Series:
    """逐元素判断缺失，返回布尔序列。"""
    return series.map(is_blank_value).astype(bool)


def to_numeric_series(series: pd.Series) -> pd.Series:
    """将序列转换为数值（无法转换的值变为 NaN）。"""
    return pd.to_numeric(series, errors="coerce")


def classify_field(series: pd.Series) -> str:
    """判定字段类型：numerical / date / text。"""
    present = series[~is_blank_series(series)]
    if present.empty:
        return "text"
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    numeric = pd.to_numeric(present, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pd.to_datetime(present.astype(str), errors="raise")
        return "date"
    except Exception:
        return "text"


def distinct_count(series: pd.Series) -> int:
    """统计非缺失唯一值数量。"""
    if classify_field(series) == "numerical":
        return int(to_numeric_series(series).dropna().nunique())
    return int(series[~is_blank_series(series)].nunique())


def is_categorical_field(series: pd.Series) -> bool:
    """数值字段且唯一值数量不超过阈值时为分类字段；文本字段不作为分类字段。"""
    return (classify_field(series) == "numerical"
            and distinct_count(series) <= CATEGORY_MAX_DISTINCT)


def fields_of_kind(df: pd.DataFrame, kind: str) -> list:
    """返回指定类型的字段列表。"""
    return [column for column in df.columns if classify_field(df[column]) == kind]


def build_field_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元信息表：字段名、数据类型、唯一值数量、是否分类、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        kind = classify_field(series)
        missing = int(is_blank_series(series).sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": KIND_LABELS[kind],
            "唯一值数量": distinct_count(series),
            "是否分类字段": "是" if is_categorical_field(series) else "否",
            "缺失比例": f"{ratio:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "唯一值数量", "是否分类字段", "缺失比例"])


def sheet_summary(name: str, df: pd.DataFrame) -> dict:
    """工作表概要：行数与列数。"""
    return {"name": name, "rowCount": int(df.shape[0]), "columnCount": int(df.shape[1])}


def preview_rows(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
