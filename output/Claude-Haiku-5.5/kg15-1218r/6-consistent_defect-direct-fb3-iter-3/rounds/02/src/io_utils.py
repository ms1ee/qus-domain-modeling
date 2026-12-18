"""Excel import, metadata parsing and data preview."""
import os

import pandas as pd

from analysis import field_kind

KIND_LABELS = {
    "numerical": "数值型",
    "categorical": "分类型(数值)",
    "text": "文本型",
    "date": "日期型",
}


def validate_excel_path(path):
    """Validate that the path exists and has an Excel extension."""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".xlsx", ".xls"):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return ext


def list_sheets(path):
    """Return the list of worksheet names in an Excel file."""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库（不在允许的依赖范围内），请将文件另存为 .xlsx 格式。")
    except Exception as e:
        raise ValueError(f"读取文件失败：{e}")


def load_sheets(path, sheet_names):
    """Load the given worksheets; returns {sheet_name: DataFrame}."""
    validate_excel_path(path)
    loaded = {}
    try:
        for name in sheet_names:
            loaded[name] = pd.read_excel(path, sheet_name=name)
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式。")
    except Exception as e:
        raise ValueError(f"读取工作表失败：{e}")
    return loaded


def build_metadata(df):
    """Metadata table: field names, data types, missing proportion, distinct counts."""
    rows = []
    n = len(df)
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": KIND_LABELS[field_kind(s)],
            "原始类型": str(s.dtype),
            "缺失数": missing,
            "缺失比例": f"{missing / n:.2%}" if n else "0.00%",
            "唯一值数": int(s.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def preview(df, n=10):
    """Return the first n rows of the data."""
    return df.head(n)
