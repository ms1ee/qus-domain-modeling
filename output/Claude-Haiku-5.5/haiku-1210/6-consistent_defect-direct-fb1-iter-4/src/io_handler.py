"""数据导入与元信息解析模块。"""

import os

import pandas as pd

from src.analysis import CATEGORICAL_MAX_DISTINCT, infer_column_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def load_excel(path):
    """读取 Excel 文件的所有工作表，返回 {工作表名: DataFrame}。"""
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        sheets = pd.read_excel(path, sheet_name=None)
    except ImportError as exc:
        raise ImportError(
            "读取 .xls 文件需要安装 xlrd 库，请改用 .xlsx 文件或安装 xlrd。"
        ) from exc
    except Exception as exc:
        raise ValueError(f"读取Excel文件失败：{exc}") from exc
    if not sheets:
        raise ValueError("文件中没有可用的工作表。")
    return dict(sheets)


def get_sheet_names(sheets):
    """返回工作表名称列表。"""
    return list(sheets.keys())


def get_metadata(df):
    """解析数据元信息：字段名、数据类型、统计类别、唯一值数、缺失比例。"""
    rows = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        ctype = infer_column_type(series)
        missing_ratio = float(series.isna().mean()) if total else 0.0
        nunique = int(series.nunique(dropna=True))
        if ctype == "数值型":
            role = "数值字段" if nunique > CATEGORICAL_MAX_DISTINCT else "分类字段"
        elif ctype == "日期型":
            role = "日期字段"
        else:
            role = "文本字段（非分类）"
        rows.append({
            "字段名": str(column),
            "数据类型": ctype,
            "统计类别": role,
            "唯一值数": nunique,
            "缺失比例": f"{missing_ratio:.2%}",
        })
    return pd.DataFrame(
        rows,
        columns=["字段名", "数据类型", "统计类别", "唯一值数", "缺失比例"],
    )


def preview(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)
