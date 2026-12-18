"""Excel import helpers and field metadata."""

import os

import pandas as pd

from src import analysis

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

TYPE_LABELS = {
    "numerical": "数值型",
    "categorical": "数值型",
    "date": "日期型",
    "text": "文本型",
}


def validate_excel_path(path):
    """Validate an Excel file path and return its absolute path."""
    if not path:
        raise ValueError("文件路径不能为空")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return os.path.abspath(path)


def list_sheets(path):
    """Return the list of worksheet names of an Excel file."""
    try:
        with pd.ExcelFile(path) as xf:
            return list(xf.sheet_names)
    except ImportError as exc:
        raise ValueError(f"缺少读取该格式所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def load_sheet(path, sheet_name):
    """Load one worksheet as a DataFrame."""
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError(f"缺少读取该格式所需的依赖库：{exc}") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc


def column_metadata(df):
    """Metadata rows: field name, data type, categorical flag, distinct count, missing proportion."""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        kind = analysis.classify_field(series)
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[kind],
            "是否分类字段": "是" if kind == "categorical" else "否",
            "唯一值数": int(series.nunique(dropna=True)),
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return rows


def preview(df, n=10):
    """First n rows of df."""
    return df.head(n)
