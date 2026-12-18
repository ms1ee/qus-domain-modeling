"""数据导入、工作表识别、元数据解析以及结果文件读写。"""
from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_EXCEL_EXTENSIONS = (".xlsx", ".xls")
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class ExcelFile:
    file_path: str
    format: str
    worksheet_count: int
    sheet_names: list[str] = field(default_factory=list)


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


def _engine_for(ext: str) -> str:
    return "openpyxl" if ext == ".xlsx" else "xlrd"


def open_excel_file(file_path: str) -> ExcelFile:
    """读取工作簿结构，识别工作表数量与名称。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path, engine=_engine_for(ext)) as xls:
            names = [str(n) for n in xls.sheet_names]
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，当前环境未安装该库。") from exc
    except Exception as exc:  # 文件损坏或格式不正确
        raise ValueError(f"无法读取该 Excel 文件，可能已损坏或格式不正确：{exc}") from exc
    if not names:
        raise ValueError("该工作簿中没有任何工作表。")
    return ExcelFile(file_path, ext[1:], len(names), names)


def load_worksheets(file_path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    ext = os.path.splitext(file_path)[1].lower()
    result: dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        df = pd.read_excel(file_path, sheet_name=name, engine=_engine_for(ext))
        df.columns = [str(c) for c in df.columns]
        result[name] = df
    return result


def describe_worksheet(name: str, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, row_count=len(df), column_count=len(df.columns))


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().mean() >= 0.95:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def field_metadata(df: pd.DataFrame) -> dict[str, dict]:
    """返回每个字段的元数据：dataType、missingRatio、uniqueCount。"""
    total = len(df)
    result: dict[str, dict] = {}
    for col in df.columns:
        series = df[col]
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        result[str(col)] = {
            "dataType": infer_data_type(series),
            "missingRatio": missing_ratio,
            "uniqueCount": int(series.nunique(dropna=True)),
        }
    return result


def _read_csv(file_path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(file_path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别 CSV 文件编码，请使用 UTF-8 或 GBK 编码。")


def load_table(file_path: str) -> pd.DataFrame:
    """读取 .xlsx/.xls（第一个工作表）或 .csv 文件为 DataFrame。"""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        df = _read_csv(file_path)
    elif ext in SUPPORTED_EXCEL_EXTENSIONS:
        df = pd.read_excel(file_path, engine=_engine_for(ext))
    else:
        raise ValueError("仅支持 .xlsx、.xls 或 .csv 格式的文件。")
    df.columns = [str(c) for c in df.columns]
    return df


def save_table(df: pd.DataFrame, file_path: str) -> None:
    """将 DataFrame 保存为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        df.to_csv(file_path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(file_path, index=False, engine="openpyxl")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式。")
