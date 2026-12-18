"""Excel 文件读取、工作表导入、字段元数据解析。"""
import datetime as dt
import os
import warnings
from dataclasses import dataclass, field
from typing import List

import pandas as pd

from utils import OperationError

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"
_DATE_PATTERN = r"\d{1,4}[-/.年]\d{1,2}"


@dataclass
class Workbook:
    fileName: str
    filePath: str
    fileFormat: str
    worksheetCount: int
    sheetNames: List[str] = field(default_factory=list)


def validate_excel_path(path: str):
    """校验文件路径与扩展名，返回 (绝对路径, 扩展名)。"""
    path = path.strip().strip('"').strip("'")
    if not path or not os.path.isfile(path):
        raise OperationError("文件不存在，请检查路径后重试。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise OperationError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path), ext


def engine_for_extension(ext: str) -> str:
    """根据扩展名选择 pandas 读取引擎。"""
    return "openpyxl" if ext.lower() == ".xlsx" else "xlrd"


def load_workbook(path: str) -> Workbook:
    """打开工作簿并识别工作表数量与名称。"""
    abs_path, ext = validate_excel_path(path)
    try:
        with pd.ExcelFile(abs_path, engine=engine_for_extension(ext)) as xl:
            sheets = list(xl.sheet_names)
    except ImportError:
        raise OperationError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）。")
    except Exception as exc:
        raise OperationError(f"无法打开工作簿：{exc}")
    return Workbook(
        fileName=os.path.basename(abs_path),
        filePath=abs_path,
        fileFormat=ext[1:],
        worksheetCount=len(sheets),
        sheetNames=sheets,
    )


def read_worksheet(workbook: Workbook, sheet_name: str) -> pd.DataFrame:
    """读取指定工作表，去除全空行，并统一列名为字符串。"""
    try:
        df = pd.read_excel(
            workbook.filePath,
            sheet_name=sheet_name,
            engine=engine_for_extension("." + workbook.fileFormat),
        )
    except ImportError:
        raise OperationError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）。")
    except Exception as exc:
        raise OperationError(f"读取工作表“{sheet_name}”失败：{exc}")
    df = df.dropna(axis=0, how="all")
    df.columns = [str(c) for c in df.columns]
    if df.empty:
        raise OperationError(f"工作表“{sheet_name}”没有有效数据。")
    return df.reset_index(drop=True)


def is_numeric_series(series: pd.Series) -> bool:
    """判断是否为数值型字段（排除布尔型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def infer_field_type(series: pd.Series) -> str:
    """推断字段类型：数值型 / 日期型 / 分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if is_numeric_series(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    if non_null.map(lambda v: isinstance(v, (dt.date, dt.datetime))).all():
        return TYPE_DATE
    sample = non_null.astype(str).head(200)
    if sample.str.match(_DATE_PATTERN).all():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().all():
            return TYPE_DATE
    return TYPE_CATEGORICAL


def describe_fields(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元数据表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": infer_field_type(df[col]),
            "缺失数": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows)
