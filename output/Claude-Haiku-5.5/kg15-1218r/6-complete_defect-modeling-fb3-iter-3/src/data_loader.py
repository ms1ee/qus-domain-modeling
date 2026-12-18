"""Excel import and metadata parsing."""
import os
import warnings
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_TEXT_PATTERN = r"\d{4}[-/.年]\d{1,2}"


@dataclass
class ExcelWorkbook:
    file_path: str
    file_name: str
    format: str
    sheet_names: List[str]

    @property
    def sheet_count(self) -> int:
        return len(self.sheet_names)


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class Field:
    name: str
    data_type: str
    missing_rate: float


def open_workbook(path: str) -> ExcelWorkbook:
    """Open an Excel file and identify its worksheet names."""
    path = (path or "").strip()
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(path) as excel:
            names = list(excel.sheet_names)
    except ImportError as exc:
        raise ValueError(f"缺少读取该格式所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法打开Excel文件：{exc}") from exc
    if not names:
        raise ValueError("该文件不包含任何工作表。")
    return ExcelWorkbook(
        file_path=os.path.abspath(path),
        file_name=os.path.basename(path),
        format=ext.lstrip("."),
        sheet_names=names,
    )


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets into DataFrames keyed by sheet name."""
    frames: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            frames[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise ValueError(f"缺少读取依赖库：{exc}") from exc
        except Exception as exc:
            raise ValueError(f"读取工作表「{name}」失败：{exc}") from exc
    return frames


def make_worksheet(name: str, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, row_count=len(df), column_count=len(df.columns))


def infer_data_type(series: pd.Series) -> str:
    """Classify a column as 数值 / 分类 / 日期."""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    non_null = series.dropna()
    if non_null.empty:
        return "分类"
    if all(isinstance(v, (datetime, date)) for v in non_null):
        return "日期"
    texts = non_null.astype(str)
    if texts.str.contains(DATE_TEXT_PATTERN).mean() < 0.9:
        return "分类"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(texts, errors="coerce")
    return "日期" if parsed.notna().mean() >= 0.9 else "分类"


def build_metadata(df: pd.DataFrame) -> List[Field]:
    """Return field names, data types and missing value proportions."""
    total = len(df)
    fields: List[Field] = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rate = missing / total if total else 0.0
        fields.append(Field(name=str(column), data_type=infer_data_type(df[column]), missing_rate=float(rate)))
    return fields


def preview(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    return df.head(rows)
