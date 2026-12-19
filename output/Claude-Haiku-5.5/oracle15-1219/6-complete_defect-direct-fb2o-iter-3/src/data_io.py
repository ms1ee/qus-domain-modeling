"""Excel import, metadata parsing and data preview."""
import datetime as _dt
import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """Raised when a file cannot be imported."""


def validate_file_path(path):
    """Validate an input file path and return the cleaned path."""
    if path is None or not str(path).strip():
        raise DataImportError("文件路径不能为空。")
    cleaned = str(path).strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise DataImportError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return cleaned


def list_sheets(path):
    """Return the list of worksheet names contained in an Excel file."""
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少必要的依赖库（.xls 格式需要 xlrd）。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc
    if not names:
        raise DataImportError("该文件中没有任何工作表。")
    return names


def load_sheets(path, sheet_names=None):
    """Load the given worksheets (all worksheets when None) into a dict."""
    available = list_sheets(path)
    if sheet_names is None:
        sheet_names = available
    if not sheet_names:
        raise DataImportError("未选择任何工作表。")
    unknown = [name for name in sheet_names if name not in available]
    if unknown:
        raise DataImportError("工作表不存在：" + "、".join(str(n) for n in unknown))
    datasets = {}
    for name in sheet_names:
        try:
            datasets[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise DataImportError(f"读取工作表“{name}”失败：{exc}") from exc
    return datasets


def infer_column_type(series):
    """Infer the field type: 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200)
    if all(isinstance(v, (_dt.date, _dt.datetime, pd.Timestamp)) for v in sample):
        return "date"
    return "categorical"


def get_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = f"{missing / total:.2%}" if total else "0.00%"
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "缺失数": missing,
            "缺失比例": ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview_data(df, rows=5):
    """Return the first `rows` rows of the DataFrame."""
    if not isinstance(rows, int) or rows <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
