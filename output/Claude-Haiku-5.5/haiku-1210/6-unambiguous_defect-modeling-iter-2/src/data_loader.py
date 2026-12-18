"""Excel 数据文件读取、工作表识别与字段元数据解析模块。"""
import os
import warnings
from dataclasses import dataclass, field
from typing import List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class DataFile:
    filePath: str
    fileFormat: str
    worksheetCount: int
    sheetNames: List[str] = field(default_factory=list)


def open_excel_file(file_path):
    """检查并打开 Excel 文件，识别工作表数量与名称。"""
    path = file_path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要安装 xlrd 库") from exc
    if not names:
        raise ValueError("文件中没有任何工作表")
    return DataFile(
        filePath=os.path.abspath(path),
        fileFormat=ext.lstrip("."),
        worksheetCount=len(names),
        sheetNames=names,
    )


def read_worksheets(data_file, sheet_names):
    """读取指定名称的工作表，返回 {工作表名: DataFrame}。"""
    for name in sheet_names:
        if name not in data_file.sheetNames:
            raise ValueError(f"工作表不存在：{name}")
    frames = pd.read_excel(data_file.filePath, sheet_name=list(sheet_names))
    return {name: frames[name] for name in sheet_names}


def infer_field_type(series):
    """判断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    as_text = non_null.astype(str).str.strip()
    numeric_ratio = pd.to_numeric(as_text, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def field_metadata(df):
    """解析字段元数据：字段名、数据类型、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "name": str(col),
            "dataType": infer_field_type(df[col]),
            "missingProportion": (missing / total) if total else 0.0,
        })
    return rows


def preview_rows(df, n):
    """返回前 n 行数据用于预览。"""
    return df.head(n)
