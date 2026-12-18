"""Excel 数据导入、工作表识别与元数据解析。"""

import os

import pandas as pd

from .utils import detect_field_type, is_numerical_field, is_numeric_column

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    validate_excel_path(path)
    with pd.ExcelFile(path) as xls:
        return list(xls.sheet_names)


def load_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    with pd.ExcelFile(path) as xls:
        available = list(xls.sheet_names)
        names = available if sheet_names is None else list(sheet_names)
        for name in names:
            if name not in available:
                raise ValueError(f"工作表不存在：{name}")
        return {name: xls.parse(name) for name in names}


def get_metadata(df):
    """生成元数据表：字段名、数据类型、统计类别、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        if is_numeric_column(series):
            category = "数值型" if is_numerical_field(series) else "分类型"
        else:
            category = "—"
        rows.append({
            "字段名": str(col),
            "数据类型": detect_field_type(series),
            "统计类别": category,
            "缺失数量": missing,
            "缺失比例": f"{missing / total * 100:.2f}%" if total else "0.00%",
        })
    return pd.DataFrame(rows)


def preview(df, n=10):
    """返回前 n 行数据用于预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
