"""数据读取、元数据解析与文件导出。"""

import codecs
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

from analysis import is_numerical_field, is_numeric_series

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_PARSE_THRESHOLD = 0.8
TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


class DataIOError(Exception):
    """文件读写相关错误（携带中文提示信息）。"""


def validate_file_path(raw_path):
    path = (raw_path or "").strip().strip('"').strip("'")
    if not path:
        raise DataIOError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataIOError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataIOError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise DataIOError(f"缺少读取该文件所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataIOError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise DataIOError("该文件中没有工作表。")
    return names


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    if not sheet_names:
        raise DataIOError("请至少选择一个工作表。")
    try:
        data = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise DataIOError(f"缺少读取该文件所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataIOError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in sheet_names}


def parse_dates(values):
    """尽量解析日期，无法解析的值返回 NaT。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(values, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(values, errors="coerce")


def infer_column_type(series):
    """返回 numerical / date / text。"""
    if ptypes.is_bool_dtype(series):
        return "text"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    sample = non_null.astype(str).head(200)
    has_separator = sample.str.contains(r"[-/:.年月日T]", regex=True)
    parsed = parse_dates(sample)
    ratio = float((parsed.notna() & has_separator).mean())
    return "date" if ratio >= DATE_PARSE_THRESHOLD else "text"


def build_metadata(df):
    """解析字段元数据：名称、存储类型、数据类型、缺失比例等。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        col_type = infer_column_type(series)
        label = TYPE_LABELS[col_type]
        if col_type == "numerical" and not is_numerical_field(series):
            label = "数值型（分类）"
        missing = int(series.isna().sum())
        rows.append({
            "name": str(column),
            "dtype": str(series.dtype),
            "type": col_type,
            "type_label": label,
            "missing_count": missing,
            "missing_ratio": round(missing / total, 4) if total else 0.0,
            "unique_count": int(series.nunique(dropna=True)),
        })
    return rows


def validate_delimiter(delimiter):
    if delimiter is None or len(delimiter) != 1:
        raise DataIOError("分隔符必须为单个字符。")
    return delimiter


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise DataIOError(f"不支持的编码：{encoding}") from exc
    return encoding


def safe_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip(" .")
    return cleaned or "unnamed"


def export_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    try:
        df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    except OSError as exc:
        raise DataIOError(f"导出 CSV 失败：{exc}") from exc
    return path


def export_csv_batch(parts, directory, delimiter=",", encoding="utf-8-sig"):
    """将多个数据集分别导出为 CSV 文件，返回文件路径列表。"""
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        raise DataIOError(f"无法创建目录：{exc}") from exc
    paths = []
    used = set()
    for name, df in parts.items():
        base = safe_filename(name)
        filename = f"{base}.csv"
        index = 1
        while filename.lower() in used:
            index += 1
            filename = f"{base}_{index}.csv"
        used.add(filename.lower())
        paths.append(export_csv(df, os.path.join(directory, filename), delimiter, encoding))
    return paths


def export_excel(parts, path):
    """将多个数据集分别写入同一个 Excel 文件的不同工作表。"""
    if not parts:
        raise DataIOError("没有可导出的数据。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, df in parts.items():
                df.to_excel(writer, sheet_name=name, index=False)
    except Exception as exc:
        raise DataIOError(f"导出 Excel 失败：{exc}") from exc
    return path


def is_numeric_column(df, column):
    return column in df.columns and is_numeric_series(df[column])
