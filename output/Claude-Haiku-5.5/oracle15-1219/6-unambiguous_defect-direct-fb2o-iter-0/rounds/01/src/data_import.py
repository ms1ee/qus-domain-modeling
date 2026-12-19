"""Excel import, worksheet discovery and metadata parsing."""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def validate_excel_path(path):
    """Check that the path exists and has a supported Excel extension."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """Return the list of worksheet names contained in an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xl:
            return list(xl.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 Excel 文件失败，请确认已安装 openpyxl（.xlsx）或 xlrd（.xls）。") from exc


def read_worksheets(path, sheet_names=None):
    """Read one or several worksheets and return a dict {sheet_name: DataFrame}."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xl:
            available = list(xl.sheet_names)
            targets = available if not sheet_names else list(sheet_names)
            missing = [name for name in targets if name not in available]
            if missing:
                raise ValueError(f"工作表不存在：{', '.join(missing)}")
            return {name: xl.parse(sheet_name=name) for name in targets}
    except ImportError as exc:
        raise ImportError("读取 Excel 文件失败，请确认已安装 openpyxl（.xlsx）或 xlrd（.xls）。") from exc


def detect_column_type(series):
    """Classify a column as 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    as_text = non_null.astype(str).str.strip().head(500)
    if pd.to_numeric(as_text, errors="coerce").notna().mean() >= 0.95:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_metadata(df):
    """Return a DataFrame describing field names, data types and missing proportions."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[detect_column_type(series)],
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例"])


def preview(df, n=DEFAULT_PREVIEW_ROWS):
    """Return the first n rows of the DataFrame."""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
