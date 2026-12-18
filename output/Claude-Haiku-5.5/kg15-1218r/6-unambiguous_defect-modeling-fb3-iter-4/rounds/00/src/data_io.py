"""Excel import, metadata parsing and data preview helpers."""
import os
import warnings

import pandas as pd

from models import DataFile, FieldMetadata

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def open_data_file(file_path: str) -> DataFile:
    """Inspect an Excel file and return its worksheet information."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        excel = pd.ExcelFile(file_path)
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    try:
        names = [str(n) for n in excel.sheet_names]
    finally:
        excel.close()
    return DataFile(
        file_path=os.path.abspath(file_path),
        file_format=ext[1:],
        sheet_count=len(names),
        sheet_names=names,
    )


def read_sheets(file_path: str, sheet_names: list[str]) -> dict:
    """Read the given worksheets; returns {sheet_name: DataFrame}."""
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(file_path, sheet_name=name)
        except Exception as exc:
            raise ValueError(f"读取工作表“{name}”失败：{exc}") from exc
    return result


def detect_data_type(series: pd.Series) -> str:
    """Return 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return "categorical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_field_metadata(df: pd.DataFrame) -> list:
    """Return FieldMetadata for every column."""
    result = []
    for col in df.columns:
        proportion = float(df[col].isna().mean()) if len(df) else 0.0
        result.append(FieldMetadata(name=str(col), data_type=detect_data_type(df[col]),
                                    missing_proportion=proportion))
    return result


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Return the first n rows."""
    return df.head(n)


def load_mapping_file(path: str) -> dict:
    """Load a two-column mapping table (original value, new value) from CSV or Excel."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif ext in SUPPORTED_EXTENSIONS:
        df = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("映射文件仅支持 CSV 或 Excel 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if str(old).strip() == "":
            continue
        mapping[str(old)] = str(new)
    if not mapping:
        raise ValueError("映射文件中没有有效的映射条目。")
    return mapping
