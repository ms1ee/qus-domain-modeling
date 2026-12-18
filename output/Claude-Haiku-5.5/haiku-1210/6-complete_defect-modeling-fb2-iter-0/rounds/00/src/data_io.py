"""Excel import, metadata parsing, data preview and workbook export."""
import os
import warnings

import pandas as pd

from models import DataFile, Field, Worksheet

SUPPORTED_FORMATS = {".xlsx": "xlsx", ".xls": "xls"}

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"
DATA_TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}


class DataImportError(Exception):
    """Raised when a data file cannot be opened or read."""


def normalize_path(path_text):
    """Return an absolute path from user input (quotes and ~ handled)."""
    cleaned = path_text.strip().strip('"').strip("'")
    return os.path.abspath(os.path.expanduser(cleaned))


def open_data_file(path_text):
    """Validate a file path and return a DataFile describing it."""
    path = normalize_path(path_text)
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_FORMATS:
        raise DataImportError("文件格式不支持，仅支持 .xlsx 或 .xls 格式。")
    return DataFile(os.path.basename(path), path, SUPPORTED_FORMATS[extension])


def load_all_sheets(data_file):
    """Read every worksheet of the file into a dict {sheet_name: DataFrame}."""
    engine = "openpyxl" if data_file.format == "xlsx" else "xlrd"
    try:
        with pd.ExcelFile(data_file.file_path, engine=engine) as workbook:
            sheets = {name: workbook.parse(name) for name in workbook.sheet_names}
    except ImportError as exc:
        raise DataImportError(f"缺少读取该格式所需的解析库：{exc}") from exc
    except Exception as exc:
        raise DataImportError(f"读取文件失败：{exc}") from exc
    if not sheets:
        raise DataImportError("该文件中没有可用的工作表。")
    return sheets


def list_worksheets(sheets):
    """Build Worksheet descriptions from loaded sheets."""
    return [Worksheet(name, int(len(df)), int(df.shape[1])) for name, df in sheets.items()]


def _looks_like_date(non_null):
    sample = non_null.astype(str).head(200)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError):
        return False
    return bool(parsed.notna().mean() >= 0.9)


def infer_data_type(series):
    """Classify a column as numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().mean() >= 0.95:
        return NUMERICAL
    if _looks_like_date(non_null):
        return DATE
    return CATEGORICAL


def get_field_metadata(df):
    """Return Field descriptions (name, data type, missing proportion) for all columns."""
    total = len(df)
    fields = []
    for column in df.columns:
        series = df[column]
        missing = float(series.isna().mean()) if total else 0.0
        fields.append(Field(str(column), infer_data_type(series), missing))
    return fields


def preview_rows(df, n):
    """Return the first n rows of the data."""
    return df.head(n)


def export_workbook(sheets, path):
    """Write a dict {sheet_name: DataFrame} into an .xlsx file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return path
