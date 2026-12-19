"""Excel import, metadata parsing, data preview and Excel output."""
import datetime as dt
import os

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def _engine_for(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")
    if ext == ".xlsx":
        return "openpyxl"
    try:
        import xlrd  # noqa: F401
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，当前环境未安装，请将文件另存为 .xlsx 后再导入。") from exc
    return "xlrd"


def read_workbook_info(path: str) -> dict:
    """Parse a workbook and return its file info and worksheet names."""
    if not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径。")
    engine = _engine_for(path)
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            sheet_names = list(xls.sheet_names)
    except Exception as exc:
        raise ValueError(f"无法解析Excel文件：{exc}") from exc
    return {
        "file_name": os.path.basename(path),
        "file_path": os.path.abspath(path),
        "format": os.path.splitext(path)[1].lower().lstrip("."),
        "worksheet_count": len(sheet_names),
        "sheet_names": sheet_names,
    }


def load_worksheets(path: str, sheet_names) -> dict:
    """Load the given worksheets; returns {sheet_name: DataFrame}."""
    engine = _engine_for(path)
    result = {}
    for name in sheet_names:
        df = pd.read_excel(path, sheet_name=name, engine=engine)
        df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
        result[name] = df
    return result


def infer_data_type(series: pd.Series) -> str:
    """Classify a column as numerical, categorical or date."""
    if ptypes.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if ptypes.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if ptypes.is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if not non_null.empty and non_null.map(lambda v: isinstance(v, (dt.datetime, dt.date))).all():
        return TYPE_DATE
    return TYPE_CATEGORICAL


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Return field name, data type, missing count and missing ratio per field."""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": infer_data_type(df[col]),
            "缺失数": missing,
            "缺失比例": round(ratio, 4),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    return df.head(rows)


def write_excel(path: str, sheets: dict) -> None:
    """Write {sheet_name: DataFrame} into one Excel file."""
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
