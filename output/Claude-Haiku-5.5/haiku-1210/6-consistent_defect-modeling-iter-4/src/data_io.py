"""Excel 数据读取、元数据解析与文件写出。"""
from __future__ import annotations

import os
import warnings

import pandas as pd

from src.models import DataFile, FieldInfo, Worksheet

CATEGORY_DISTINCT_LIMIT = 10
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


def open_data_file(path: str) -> DataFile:
    """校验并封装数据文件信息。"""
    full = os.path.abspath(os.path.expanduser(path.strip().strip('"').strip("'")))
    if not os.path.isfile(full):
        raise FileNotFoundError(f"文件不存在：{full}")
    ext = os.path.splitext(full)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return DataFile(file_path=full, file_name=os.path.basename(full), format=ext[1:])


def _engine(data_file: DataFile) -> str:
    if data_file.format == "xlsx":
        return "openpyxl"
    try:
        import xlrd  # noqa: F401  仅用于读取 .xls，未安装时给出中文提示
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境未安装，请改用 .xlsx 文件。") from exc
    return "xlrd"


def list_worksheets(data_file: DataFile) -> list[str]:
    """返回文件中所有工作表名称。"""
    engine = _engine(data_file)
    try:
        with pd.ExcelFile(data_file.file_path, engine=engine) as xls:
            return [str(name) for name in xls.sheet_names]
    except Exception as exc:
        raise ValueError(f"无法读取该 Excel 文件：{exc}") from exc


def load_worksheet(data_file: DataFile, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表并自动推断字段类型。"""
    engine = _engine(data_file)
    try:
        raw = pd.read_excel(data_file.file_path, sheet_name=sheet_name, engine=engine)
    except Exception as exc:
        raise ValueError(f"读取工作表“{sheet_name}”失败：{exc}") from exc
    raw.columns = [str(c) for c in raw.columns]
    return infer_column_types(raw)


def infer_column_types(df: pd.DataFrame) -> pd.DataFrame:
    """将文本列尝试转换为数值或日期类型。"""
    result = df.copy()
    for col in result.columns:
        series = result[col]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        non_null = series.dropna()
        if non_null.empty:
            continue
        converted = pd.to_numeric(non_null, errors="coerce")
        if converted.notna().all():
            result[col] = pd.to_numeric(series, errors="coerce")
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pd.to_datetime(non_null, errors="raise")
        except (ValueError, TypeError, OverflowError):
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result[col] = pd.to_datetime(series, errors="coerce")
    return result


def classify_column(series: pd.Series) -> str:
    """字段数据类型：numerical（数值）、date（日期）、text（文本）。"""
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    return "text"


def build_field_infos(df: pd.DataFrame) -> list[FieldInfo]:
    """解析字段元数据：类型、缺失率、唯一值数量、是否分类字段。"""
    infos: list[FieldInfo] = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        data_type = classify_column(series)
        distinct = int(series.nunique(dropna=True))
        missing = float(series.isna().sum() / total) if total else 0.0
        is_categorical = data_type == "numerical" and distinct <= CATEGORY_DISTINCT_LIMIT
        infos.append(FieldInfo(
            name=str(col),
            data_type=data_type,
            missing_rate=missing,
            distinct_count=distinct,
            is_categorical=is_categorical,
        ))
    return infos


def build_worksheet(name: str, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, row_count=len(df), column_count=len(df.columns))


def missing_record_summary(df: pd.DataFrame) -> dict:
    """按记录维度统计缺失情况（不提供字段级缺失统计）。"""
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "complete_records": total - with_missing,
        "missing_record_ratio": (with_missing / total) if total else 0.0,
    }


def save_excel(path: str, sheets: dict) -> None:
    """将若干 DataFrame 写入同一个 Excel 文件的不同工作表。"""
    if not sheets:
        raise ValueError("没有可写入的数据。")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=str(name)[:31], index=False)


def save_csv(df: pd.DataFrame, path: str, delimiter: str = ",", encoding: str = "utf-8-sig") -> None:
    """写出 CSV 文件。"""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
