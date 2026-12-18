"""Excel import, sheet discovery, field classification, metadata and preview."""
import os
import warnings
from typing import Dict

import pandas as pd
from pandas.api import types as ptypes

KIND_NUMERIC = "numeric"
KIND_CATEGORICAL = "categorical"
KIND_DATE = "date"
KIND_LABELS = {
    KIND_NUMERIC: "数值型",
    KIND_CATEGORICAL: "分类型",
    KIND_DATE: "日期型",
}

SUPPORTED_EXTENSIONS = {".xlsx": "openpyxl", ".xls": "xlrd"}
DATE_SAMPLE_SIZE = 200
DATE_PARSE_THRESHOLD = 0.9


class Workbook:
    """表示一个Excel工作簿，负责识别工作表并读取指定工作表。"""

    def __init__(self, file_path: str):
        path = file_path.strip().strip('"').strip("'")
        ext = os.path.splitext(path)[1].lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        self.file_path = os.path.abspath(path)
        self.file_format = ext.lstrip(".")
        try:
            self._excel = pd.ExcelFile(self.file_path, engine=SUPPORTED_EXTENSIONS[ext])
        except ImportError:
            raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境未安装，请将文件另存为 .xlsx 后重试。")
        except Exception as exc:
            raise ValueError(f"无法读取Excel文件：{exc}")
        self.sheet_names = [str(name) for name in self._excel.sheet_names]

    @property
    def sheet_count(self) -> int:
        return len(self.sheet_names)

    def read_sheet(self, name: str) -> pd.DataFrame:
        if name not in self.sheet_names:
            raise ValueError(f"工作表不存在：{name}")
        df = self._excel.parse(name)
        df = df.dropna(how="all").reset_index(drop=True)
        df.columns = [str(col) for col in df.columns]
        return df

    def close(self) -> None:
        close_func = getattr(self._excel, "close", None)
        if callable(close_func):
            close_func()


def classify_column(series: pd.Series) -> str:
    """返回字段类别：numeric / categorical / date。"""
    if ptypes.is_bool_dtype(series):
        return KIND_CATEGORICAL
    if ptypes.is_datetime64_any_dtype(series):
        return KIND_DATE
    if ptypes.is_numeric_dtype(series):
        return KIND_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return KIND_CATEGORICAL
    sample = non_null.head(DATE_SAMPLE_SIZE).astype(str)
    if _looks_like_date(sample):
        return KIND_DATE
    return KIND_CATEGORICAL


def _looks_like_date(sample: pd.Series) -> bool:
    if sample.str.fullmatch(r"\d+").all():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return False
    return bool(parsed.notna().mean() >= DATE_PARSE_THRESHOLD)


def get_column_kinds(df: pd.DataFrame) -> Dict[str, str]:
    return {col: classify_column(df[col]) for col in df.columns}


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元数据：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": KIND_LABELS[classify_column(series)],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
