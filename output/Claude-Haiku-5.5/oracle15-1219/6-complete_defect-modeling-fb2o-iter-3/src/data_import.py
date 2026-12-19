"""Excel import, worksheet discovery and metadata parsing."""

import os
import warnings
from datetime import datetime

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"


def validate_file_path(file_path):
    if not file_path or not os.path.isfile(file_path):
        raise ValueError("文件不存在，请检查文件路径。")
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_worksheets(file_path):
    """Return the list of worksheet names of an Excel file."""
    validate_file_path(file_path)
    try:
        with pd.ExcelFile(file_path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件需要额外的解析库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def get_file_info(file_path):
    """Return file-level information (DataFile attributes plus sheet names)."""
    names = list_worksheets(file_path)
    extension = os.path.splitext(file_path)[1].lower()
    return {
        "filePath": os.path.abspath(file_path),
        "fileName": os.path.basename(file_path),
        "format": extension.lstrip("."),
        "worksheetCount": len(names),
        "sheetNames": names,
    }


def load_worksheets(file_path, sheet_names=None):
    """Load the selected worksheets (all worksheets when sheet_names is None)."""
    available = list_worksheets(file_path)
    if sheet_names is None:
        sheet_names = available
    if not sheet_names:
        raise ValueError("请至少选择一个工作表。")
    unknown = [name for name in sheet_names if name not in available]
    if unknown:
        raise ValueError("工作表不存在：" + "、".join(unknown))
    try:
        frames = pd.read_excel(file_path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise ValueError("读取该文件需要额外的解析库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"工作表读取失败：{exc}") from exc
    return {name: frames[name] for name in sheet_names}


def get_worksheet_info(name, df):
    return {
        "name": name,
        "rowCount": int(len(df)),
        "columnCount": int(df.shape[1]),
        "isSelected": True,
    }


def detect_column_type(series) -> str:
    """Classify a column as numerical, categorical or date."""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    as_text = non_null.head(200).astype(str)
    numeric_ratio = pd.to_numeric(as_text, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return CATEGORICAL
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE
    return CATEGORICAL


def build_metadata_report(df):
    """Metadata report: field names, data types and missing value proportions."""
    total = len(df)
    fields = []
    for column in df.columns:
        series = df[column]
        proportion = float(series.isna().mean()) if total else 0.0
        fields.append({
            "name": str(column),
            "dataType": detect_column_type(series),
            "missingValueProportion": proportion,
        })
    return {"generatedAt": datetime.now(), "fieldCount": len(fields), "fields": fields}


def preview_data(df, row_count):
    if not isinstance(row_count, int) or row_count < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(row_count)
