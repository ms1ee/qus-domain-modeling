"""数据导入、元数据解析、数据预览与 Excel/CSV 读写模块。"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set

import pandas as pd

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

EXCEL_EXTENSIONS = (".xlsx", ".xls")
TABLE_EXTENSIONS = (".xlsx", ".xls", ".csv")
MAX_SHEET_NAME_LENGTH = 31
MAX_FILE_NAME_LENGTH = 80

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]\r\n\t]')
_DATE_PATTERNS = (
    re.compile(r"\d{4}[-/.年]\d{1,2}"),
    re.compile(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"),
)


class DataImportError(Exception):
    """数据导入、读取或写出失败时抛出的异常。"""


@dataclass
class Workbook:
    """Excel 工作簿信息。"""

    filePath: str
    fileName: str
    fileFormat: str
    sheetCount: int
    sheetNames: List[str] = field(default_factory=list)


@dataclass
class Field:
    """字段元数据。"""

    name: str
    dataType: str
    missingRate: float


def _clean_path(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


def _check_extension(path: str, allowed: Sequence[str]) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext not in allowed:
        raise DataImportError(f"不支持的文件格式，允许的格式：{', '.join(allowed)}")
    if ext == ".xls" and importlib.util.find_spec("xlrd") is None:
        raise DataImportError(
            "读取 .xls 文件需要 xlrd 库，当前环境未安装。请将文件另存为 .xlsx 后重试。"
        )
    return ext


def open_workbook(file_path: str) -> Workbook:
    """打开 Excel 文件并识别工作表数量与名称。"""
    path = _clean_path(file_path)
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = _check_extension(path, EXCEL_EXTENSIONS)
    abs_path = os.path.abspath(path)
    try:
        with pd.ExcelFile(abs_path) as excel:
            names = [str(name) for name in excel.sheet_names]
    except Exception as exc:  # pandas/openpyxl 抛出的异常类型较多
        raise DataImportError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise DataImportError("该文件中没有任何工作表。")
    return Workbook(
        filePath=abs_path,
        fileName=os.path.basename(abs_path),
        fileFormat=ext[1:],
        sheetCount=len(names),
        sheetNames=names,
    )


def load_sheet(workbook: Workbook, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表，去除完全空白的行与列。"""
    if sheet_name not in workbook.sheetNames:
        raise DataImportError(f"工作表不存在：{sheet_name}")
    try:
        raw = pd.read_excel(workbook.filePath, sheet_name=sheet_name)
    except Exception as exc:
        raise DataImportError(f"读取工作表“{sheet_name}”失败：{exc}") from exc
    raw = raw.dropna(how="all").dropna(axis=1, how="all")
    raw.columns = [str(c).strip() for c in raw.columns]
    return raw.reset_index(drop=True)


def load_sheets(workbook: Workbook, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表。"""
    return {name: load_sheet(workbook, name) for name in sheet_names}


def load_table(file_path: str) -> pd.DataFrame:
    """读取表格文件（.xlsx/.xls 读取第一个工作表，.csv 直接读取）。"""
    path = _clean_path(file_path)
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = _check_extension(path, TABLE_EXTENSIONS)
    abs_path = os.path.abspath(path)
    try:
        if ext == ".csv":
            return pd.read_csv(abs_path, encoding="utf-8-sig")
        return pd.read_excel(abs_path, sheet_name=0)
    except Exception as exc:
        raise DataImportError(f"读取文件失败：{exc}") from exc


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical（数值）、date（日期）或 categorical（分类）。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    values = series.dropna()
    if values.empty:
        return CATEGORICAL
    sample = list(values.head(200))
    if all(isinstance(v, (_dt.date, _dt.datetime, pd.Timestamp)) for v in sample):
        return DATE
    if not all(isinstance(v, str) for v in sample):
        return CATEGORICAL
    texts = [v.strip() for v in sample]
    if not all(any(p.search(t) for p in _DATE_PATTERNS) for t in texts):
        return CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(pd.Series(texts), errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return CATEGORICAL
    return DATE if parsed.notna().mean() >= 0.9 else CATEGORICAL


def get_field_metadata(df: pd.DataFrame) -> List[Field]:
    """解析字段名称、数据类型与缺失值比例。"""
    total = len(df)
    result: List[Field] = []
    for column in df.columns:
        series = df[column]
        missing_rate = float(series.isna().sum() / total) if total else 0.0
        result.append(Field(name=str(column), dataType=infer_data_type(series), missingRate=missing_rate))
    return result


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)


def _unique_name(base: str, used: Set[str], max_length: int) -> str:
    used_lower = {u.lower() for u in used}
    candidate = base[:max_length]
    index = 1
    while candidate.lower() in used_lower:
        suffix = f"_{index}"
        candidate = base[: max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def make_sheet_name(raw: object, used: Set[str]) -> str:
    """将任意取值转换为合法且唯一的 Excel 工作表名称。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(raw)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    return _unique_name(text, used, MAX_SHEET_NAME_LENGTH)


def make_file_name(raw: object, used: Set[str]) -> str:
    """将任意取值转换为合法且唯一的文件名（不含扩展名）。"""
    text = _INVALID_FILE_CHARS.sub("_", str(raw)).strip().strip(".").strip()
    if not text:
        text = "未命名"
    return _unique_name(text, used, MAX_FILE_NAME_LENGTH)


def export_to_excel(path: str, sheets: Dict[str, pd.DataFrame]) -> str:
    """将若干 DataFrame 分别写入同一个 Excel 文件的不同工作表。"""
    abs_path = os.path.abspath(path)
    folder = os.path.dirname(abs_path)
    try:
        os.makedirs(folder, exist_ok=True)
        used: Set[str] = set()
        with pd.ExcelWriter(abs_path, engine="openpyxl") as writer:
            for name, frame in sheets.items():
                sheet = make_sheet_name(name, used)
                frame.to_excel(writer, sheet_name=sheet, index=False)
    except OSError as exc:
        raise DataImportError(f"写入文件失败：{exc}") from exc
    return abs_path
