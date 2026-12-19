"""Excel import, metadata parsing and data preview helpers."""

import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值", "text": "文本", "date": "日期"}
DATE_PARSE_THRESHOLD = 0.9


def validate_excel_path(path):
    """Validate that the path exists and has a supported Excel extension."""
    cleaned = path.strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise ValueError(f"文件不存在：{cleaned}")
    extension = os.path.splitext(cleaned)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return cleaned


def list_sheet_names(path):
    """Return the list of worksheet names in an Excel file."""
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ValueError(
            "读取该文件缺少依赖库（.xls 文件需要 xlrd，建议转换为 .xlsx 后再导入）。"
        ) from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def load_sheets(path, sheet_names):
    """Load the given worksheets and return a dict {sheet_name: DataFrame}."""
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    frames = pd.read_excel(path, sheet_name=list(sheet_names))
    result = {}
    for name in sheet_names:
        df = frames[name]
        df.columns = [str(column) for column in df.columns]
        result[name] = df
    return result


def infer_column_type(series):
    """Return 'numerical', 'date' or 'text' for a column."""
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    if ptypes.is_bool_dtype(series):
        return "text"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "text"
    sample = values.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "date"
    return "text"


def get_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append(
            {
                "字段名": str(column),
                "数据类型": TYPE_LABELS[infer_column_type(series)],
                "缺失数": missing,
                "缺失比例": f"{ratio:.2%}",
            }
        )
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview(df, rows=10):
    """Return the first `rows` rows of the DataFrame."""
    return df.head(rows)
