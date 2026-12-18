"""Excel file import, sheet detection, column type inference and metadata parsing."""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path):
    """Validate that the path points to an existing .xlsx/.xls file."""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheets(path):
    """Return the list of worksheet names in the workbook."""
    try:
        with pd.ExcelFile(path) as xf:
            return list(xf.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该文件所需的引擎库未安装（.xls 文件需要 xlrd 库）。") from exc


def read_sheet(path, sheet_name):
    """Read a single worksheet into a DataFrame."""
    return pd.read_excel(path, sheet_name=sheet_name)


def read_sheets(path, sheet_names):
    """Read several worksheets; returns a dict {sheet_name: DataFrame}."""
    return {name: read_sheet(path, name) for name in sheet_names}


def infer_column_type(series):
    """Infer a column type: '数值' (numerical), '分类' (categorical) or '日期' (date)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    sample = series.dropna().head(100)
    if sample.empty:
        return "分类"
    texts = sample.astype(str)
    date_like = texts.str.match(r"^\d{4}[-/.年]\d{1,2}")
    if date_like.mean() >= 0.9:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return "日期"
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.9:
        return "数值"
    return "分类"


def get_metadata(df):
    """Return a DataFrame describing each field: name, type, missing count and ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(df[col]),
            "缺失数": missing,
            "缺失比例": (missing / total) if total else 0.0,
        })
    return pd.DataFrame(rows)


def preview(df, n=10):
    """Return the first n rows of the DataFrame."""
    if n < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
