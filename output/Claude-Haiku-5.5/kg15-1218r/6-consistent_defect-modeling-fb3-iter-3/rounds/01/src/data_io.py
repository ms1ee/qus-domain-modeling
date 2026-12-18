"""Workbook import, data type detection, metadata report and preview."""

import datetime as _dt
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from analysis import CATEGORICAL_MAX_DISTINCT

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10
_DATE_PATTERN = re.compile(r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")
_ENGINES = {".xlsx": "openpyxl", ".xls": "xlrd"}
_TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}


@dataclass
class Workbook:
    filePath: str
    format: str
    sheetCount: int
    sheetNames: List[str] = field(default_factory=list)


@dataclass
class FieldInfo:
    name: str
    dataType: str
    distinctCount: int
    missingRatio: float
    isCategorical: bool


def open_workbook(file_path: str) -> Workbook:
    """Open an Excel workbook and identify its worksheets."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path, engine=_ENGINES[ext]) as xl:
            names = [str(n) for n in xl.sheet_names]
    except ImportError as exc:
        raise ValueError(f"读取 {ext} 文件缺少依赖库({exc})，请安装对应依赖或转换为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件: {exc}") from exc
    if not names:
        raise ValueError("工作簿中没有任何工作表。")
    return Workbook(os.path.abspath(file_path), ext.lstrip("."), len(names), names)


def read_sheets(workbook: Workbook, sheet_names: Optional[List[str]] = None) -> Dict[str, pd.DataFrame]:
    """Read the requested worksheets (all worksheets when sheet_names is None)."""
    names = sheet_names or workbook.sheetNames
    engine = _ENGINES["." + workbook.format]
    result: Dict[str, pd.DataFrame] = {}
    for name in names:
        if name not in workbook.sheetNames:
            raise ValueError(f"工作表不存在: {name}")
        try:
            df = pd.read_excel(workbook.filePath, sheet_name=name, engine=engine)
        except ImportError as exc:
            raise ValueError(f"读取工作表需要依赖库({exc})，请转换为 .xlsx 格式后重试。") from exc
        df.columns = [str(c) for c in df.columns]
        result[name] = df
    return result


def infer_data_type(series: pd.Series) -> str:
    """Return 'numerical', 'date' or 'text'."""
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    sample = non_null.head(200)
    if all(isinstance(v, _dt.date) for v in sample):
        return "date"
    if all(isinstance(v, str) and _DATE_PATTERN.match(v) for v in sample):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().all():
            return "date"
    return "text"


def build_field_infos(df: pd.DataFrame) -> List[FieldInfo]:
    infos: List[FieldInfo] = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        data_type = infer_data_type(series)
        distinct = int(series.dropna().nunique())
        missing = float(series.isna().sum()) / total if total else 0.0
        is_categorical = data_type == "numerical" and distinct <= CATEGORICAL_MAX_DISTINCT
        infos.append(FieldInfo(str(col), data_type, distinct, missing, is_categorical))
    return infos


def metadata_table(df: pd.DataFrame) -> pd.DataFrame:
    """Human-readable metadata report for display."""
    rows = []
    for info in build_field_infos(df):
        rows.append({
            "字段名": info.name,
            "数据类型": _TYPE_LABELS[info.dataType],
            "不同值数量": info.distinctCount,
            "缺失比例": f"{info.missingRatio:.2%}",
            "是否分类字段": "是" if info.isCategorical else "否",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "不同值数量", "缺失比例", "是否分类字段"])


def preview_rows(df: pd.DataFrame, rows: int = DEFAULT_PREVIEW_ROWS) -> pd.DataFrame:
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
