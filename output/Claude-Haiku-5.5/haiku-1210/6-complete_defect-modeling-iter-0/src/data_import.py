"""Excel import, worksheet discovery, data type inference and metadata parsing."""
import os
import warnings
from typing import Dict, List, Optional, Tuple

import pandas as pd

from models import Dataset, FieldMetadata, Workbook, Worksheet

SUPPORTED_FORMATS = {"xlsx": "openpyxl", "xls": "xlrd"}

DATA_TYPE_NUMERICAL = "numerical"
DATA_TYPE_CATEGORICAL = "categorical"
DATA_TYPE_DATE = "date"
DATA_TYPE_LABELS = {
    DATA_TYPE_NUMERICAL: "数值",
    DATA_TYPE_CATEGORICAL: "分类",
    DATA_TYPE_DATE: "日期",
}
NUMERIC_CONVERSION_THRESHOLD = 0.95
DATE_CONVERSION_THRESHOLD = 0.9


def validate_file_format(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower().lstrip(".")
    if ext not in SUPPORTED_FORMATS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")
    return ext


def inspect_workbook(file_path: str) -> Tuple[Workbook, List[Worksheet]]:
    """Return workbook information and the list of worksheets it contains."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    file_format = validate_file_format(file_path)
    engine = SUPPORTED_FORMATS[file_format]
    try:
        with pd.ExcelFile(file_path, engine=engine) as excel_file:
            names = list(excel_file.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境不可用，"
                         "请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取该Excel文件，请确认文件未损坏：{exc}") from exc
    if not names:
        raise ValueError("该Excel文件不包含任何工作表。")
    workbook = Workbook(file_path=file_path, file_format=file_format, sheet_count=len(names))
    worksheets = [Worksheet(name=name, index=idx) for idx, name in enumerate(names)]
    return workbook, worksheets


def read_worksheets(file_path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets into DataFrames keyed by sheet name."""
    file_format = validate_file_format(file_path)
    engine = SUPPORTED_FORMATS[file_format]
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            df = pd.read_excel(file_path, sheet_name=name, engine=engine)
        except ImportError as exc:
            raise ValueError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式。") from exc
        except Exception as exc:
            raise ValueError(f"读取工作表“{name}”失败：{exc}") from exc
        df.columns = [str(column).strip() for column in df.columns]
        result[name] = df
    return result


def coerce_numeric(series: pd.Series) -> Optional[pd.Series]:
    """Return a numeric view of the series, or None if the series is not numerical."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series
    non_null = series.dropna()
    if non_null.empty:
        return None
    converted = pd.to_numeric(series, errors="coerce")
    ratio = converted[series.notna()].notna().mean()
    if ratio >= NUMERIC_CONVERSION_THRESHOLD:
        return converted
    return None


def infer_data_type(series: pd.Series) -> str:
    """Infer the field type: numerical, categorical or date."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATA_TYPE_DATE
    if pd.api.types.is_bool_dtype(series):
        return DATA_TYPE_CATEGORICAL
    if coerce_numeric(series) is not None:
        return DATA_TYPE_NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return DATA_TYPE_CATEGORICAL
    text = non_null.astype(str)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(text, errors="coerce")
    if parsed.notna().mean() >= DATE_CONVERSION_THRESHOLD:
        return DATA_TYPE_DATE
    return DATA_TYPE_CATEGORICAL


def get_field_metadata(df: pd.DataFrame) -> List[FieldMetadata]:
    """Return field name, inferred data type and missing value ratio for every column."""
    metadata = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        ratio = float(series.isna().sum() / total) if total else 0.0
        metadata.append(FieldMetadata(name=str(column), data_type=infer_data_type(series),
                                      missing_value_ratio=ratio))
    return metadata


def build_dataset_summary(name: str, df: pd.DataFrame) -> Dataset:
    return Dataset(name=name, row_count=len(df), column_count=len(df.columns))
