"""Excel import, worksheet information, metadata parsing and preview."""
import os
import warnings

import pandas as pd

from models import DataFile, Worksheet, Field

NUMERIC = "numerical"
CATEGORICAL = "categorical"
DATE = "date"
TYPE_LABELS = {NUMERIC: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_SAMPLE_SIZE = 200
DATE_RATIO_THRESHOLD = 0.9
DATE_SEPARATOR_PATTERN = r"[-/:.年月日]"


def open_data_file(path: str) -> DataFile:
    """Validate the file and return its basic information."""
    if not os.path.isfile(path):
        raise ValueError("文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 或 .xls 文件。")
    names = list_sheet_names(path)
    return DataFile(
        filePath=os.path.abspath(path),
        fileName=os.path.basename(path),
        fileFormat=ext[1:],
        sheetCount=len(names),
    )


def list_sheet_names(path: str) -> list:
    """Return the worksheet names of an Excel file."""
    try:
        with pd.ExcelFile(path) as xl:
            return list(xl.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该文件需要额外依赖（读取 .xls 需要安装 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def load_worksheets(path: str, sheet_names: list) -> dict:
    """Load the requested worksheets into a dict keyed by sheet name."""
    result = {}
    with pd.ExcelFile(path) as xl:
        for name in sheet_names:
            result[name] = xl.parse(name)
    return result


def build_worksheet_info(name: str, index: int, df: pd.DataFrame) -> Worksheet:
    return Worksheet(name=name, index=index, rowCount=int(len(df)), columnCount=int(df.shape[1]))


def infer_data_type(series: pd.Series) -> str:
    """Classify a column as numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.astype(str).head(DATE_SAMPLE_SIZE)
    has_separator = sample.str.contains(DATE_SEPARATOR_PATTERN, regex=True).mean()
    if has_separator < DATE_RATIO_THRESHOLD:
        return CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_RATIO_THRESHOLD:
        return DATE
    return CATEGORICAL


def build_field_metadata(df: pd.DataFrame) -> list:
    """Return field name, data type and missing rate for every column."""
    total = len(df)
    fields = []
    for col in df.columns:
        series = df[col]
        missing_rate = float(series.isna().mean()) if total else 0.0
        fields.append(Field(name=str(col), dataType=infer_data_type(series), missingRate=missing_rate))
    return fields


def preview(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows of the data."""
    return df.head(n)
