"""Excel loading, worksheet listing and metadata parsing."""
import os

import pandas as pd

from data_processor import detect_field_type

EXCEL_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


def validate_excel_path(path):
    """Validate an Excel file path and return its absolute form."""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if not path.lower().endswith(EXCEL_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_worksheets(path):
    """Return the list of worksheet names of an Excel file."""
    try:
        xf = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError("读取文件失败，请确认已安装 openpyxl（.xlsx）或 xlrd（.xls）。") from exc
    try:
        return list(xf.sheet_names)
    finally:
        xf.close()


def load_worksheet(path, sheet_name):
    """Load a single worksheet as DataFrame."""
    return pd.read_excel(path, sheet_name=sheet_name)


def load_worksheets(path, sheet_names):
    """Load several worksheets. Returns dict {sheet_name: DataFrame}."""
    return {name: load_worksheet(path, name) for name in sheet_names}


def build_metadata(df):
    """Build a metadata table: field name, data type, missing ratio."""
    rows = []
    for col in df.columns:
        dtype = detect_field_type(df[col])
        ratio = float(df[col].isna().mean()) if len(df) else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[dtype],
            "缺失率": f"{ratio * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])
