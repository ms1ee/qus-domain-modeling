"""Excel import, worksheet discovery, metadata parsing and preview."""
from __future__ import annotations

import datetime as dt
import os
import warnings

import pandas as pd

from models import DataFile, Worksheet

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def normalize_path(raw: str) -> str:
    return str(raw).strip().strip('"').strip("'")


def open_data_file(path: str) -> DataFile:
    """Validate an Excel file and read its worksheet names."""
    path = normalize_path(path)
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx / .xls 格式的文件。")
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件缺少解析库（.xls 需要 xlrd），请转换为 .xlsx 后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    if not names:
        raise ValueError("该Excel文件不包含任何工作表。")
    return DataFile(
        file_path=path,
        file_format=ext.lstrip("."),
        sheet_count=len(names),
        import_time=dt.datetime.now(),
        sheet_names=names,
    )


def read_sheets(file_path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    with pd.ExcelFile(file_path) as xls:
        for name in sheet_names:
            frames[name] = xls.parse(name)
    return frames


def build_worksheets(frames: dict[str, pd.DataFrame]) -> list[Worksheet]:
    return [
        Worksheet(name=name, row_count=int(df.shape[0]), column_count=int(df.shape[1]), selected=True)
        for name, df in frames.items()
    ]


def combine_sheets(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return a single frame. With several sheets, a '工作表' column records the origin."""
    if len(frames) == 1:
        return next(iter(frames.values())).copy()
    parts = []
    for name, df in frames.items():
        part = df.copy()
        part.insert(0, "工作表", name)
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def infer_data_type(series: pd.Series) -> str:
    """Infer numerical / categorical / date type of a column."""
    s = series.dropna()
    if s.empty:
        return TYPE_CATEGORICAL
    if pd.api.types.is_bool_dtype(s):
        return TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(s):
        return TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(s):
        return TYPE_DATE
    sample = s.head(200).astype(str)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return TYPE_NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        date_ratio = pd.to_datetime(sample, errors="coerce").notna().mean()
    if date_ratio >= 0.95:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rate = round(missing / total * 100, 2) if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": infer_data_type(series),
            "缺失数": missing,
            "缺失率(%)": rate,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失率(%)"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return df.head(n)
