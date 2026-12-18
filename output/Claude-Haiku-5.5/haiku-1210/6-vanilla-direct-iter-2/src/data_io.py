"""数据导入与元数据解析。"""

import os

import pandas as pd

from analysis.statistics import CATEGORICAL, DATE, NUMERICAL, detect_field_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}


def ensure_excel_file(path):
    """检查文件存在且格式受支持。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 和 .xls 格式的文件。")


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    ensure_excel_file(path)
    try:
        xls = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError("读取该文件需要相应的解析库（读取 .xls 需要安装 xlrd）。") from exc
    try:
        return list(xls.sheet_names)
    finally:
        xls.close()


def load_worksheets(path, sheet_names):
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    ensure_excel_file(path)
    if not sheet_names:
        raise ValueError("请至少选择一个工作表。")
    data = pd.read_excel(path, sheet_name=list(sheet_names))
    return {name: data[name] for name in sheet_names}


def get_metadata(df):
    """解析数据元信息：字段名、数据类型、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[detect_field_type(series)],
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "存储类型": str(series.dtype),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数量", "缺失比例", "存储类型"])


def preview_data(df, n=10):
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
