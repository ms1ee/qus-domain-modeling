"""Excel import, metadata parsing and preview."""

import os

import pandas as pd

try:
    from .analysis import classify_column
except ImportError:
    from analysis import classify_column

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {
    "numerical": "数值型",
    "categorical": "分类型",
    "date": "日期型",
    "text": "文本型",
}
XLRD_MESSAGE = "读取 .xls 文件需要安装 xlrd 库，请安装该库或将文件另存为 .xlsx 格式。"


def validate_excel_path(path):
    """Validate that path exists and has a supported extension."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """Return the list of worksheet names in an Excel file."""
    validate_excel_path(path)
    try:
        excel_file = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError(XLRD_MESSAGE) from exc
    try:
        return list(excel_file.sheet_names)
    finally:
        excel_file.close()


def read_sheets(path, sheet_names):
    """Read the given worksheets; returns dict sheet_name -> DataFrame."""
    validate_excel_path(path)
    try:
        excel_file = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError(XLRD_MESSAGE) from exc
    try:
        return {name: excel_file.parse(name) for name in sheet_names}
    finally:
        excel_file.close()


def preview(df, n=10):
    """Return the first n rows of df."""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)


def metadata(df):
    """Field metadata: field name, data type, missing value proportion and unique value count."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        kind = classify_column(series)
        missing = float(series.isna().mean()) if total else 0.0
        rows.append({
            "字段": str(column),
            "类型": TYPE_LABELS[kind],
            "缺失比例": f"{missing:.2%}",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段", "类型", "缺失比例", "唯一值数"])
