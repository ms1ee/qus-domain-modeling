"""Excel import, worksheet loading, metadata parsing and preview."""

import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_RATIO_THRESHOLD = 0.9


@dataclass
class Worksheet:
    name: str
    index: int
    rowCount: int = 0


@dataclass
class DataFile:
    filePath: str
    format: str
    sheetCount: int
    worksheets: list = field(default_factory=list)

    def sheet_names(self):
        return [ws.name for ws in self.worksheets]


def open_excel_file(file_path):
    """Open an Excel file and identify its worksheets (no data loaded yet)."""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 或 .xls 文件。")
    try:
        with pd.ExcelFile(file_path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError(
            "读取 .xls 文件需要 xlrd 库，当前环境不可用，请将文件另存为 .xlsx 格式。"
        ) from exc
    except Exception as exc:
        raise ValueError(f"无法读取该 Excel 文件：{exc}") from exc
    worksheets = [Worksheet(name=name, index=i) for i, name in enumerate(names)]
    return DataFile(
        filePath=file_path,
        format=ext.lstrip("."),
        sheetCount=len(names),
        worksheets=worksheets,
    )


def load_worksheet(data_file, sheet_name):
    """Load one worksheet of an opened file into a DataFrame."""
    names = data_file.sheet_names()
    if sheet_name not in names:
        raise ValueError(f"工作表不存在：{sheet_name}")
    df = pd.read_excel(data_file.filePath, sheet_name=sheet_name)
    worksheet = data_file.worksheets[names.index(sheet_name)]
    worksheet.rowCount = len(df)
    return df


def load_worksheets(data_file, sheet_names):
    """Batch import several worksheets. Returns dict {sheet name: DataFrame}."""
    return {name: load_worksheet(data_file, name) for name in sheet_names}


def detect_data_type(series):
    """Classify a column as '数值型', '分类型' or '日期型'."""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= DATE_RATIO_THRESHOLD:
        return "数值型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_RATIO_THRESHOLD:
        return "日期型"
    return "分类型"


def get_metadata(df):
    """Return a table with field name, data type, missing count and missing ratio."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": detect_data_type(series),
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview(df, row_limit=5):
    """Return the first row_limit rows."""
    return df.head(row_limit)
