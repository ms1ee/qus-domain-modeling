"""数据导入模块：Excel工作表识别、数据读取、元数据解析。"""

import os

import pandas as pd

from src.analysis import infer_field_type, is_categorical_field

EXCEL_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


def check_excel_file(path):
    """校验 Excel 文件路径与格式。"""
    if not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径。")
    if os.path.splitext(path)[1].lower() not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def _xls_error(exc):
    return RuntimeError(f"读取工作簿失败（.xls 格式需要安装 xlrd 库）：{exc}")


def list_sheet_names(path) -> list:
    """返回 Excel 文件中的所有工作表名称。"""
    check_excel_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise _xls_error(exc) from exc


def read_excel_sheets(path, sheet_names=None) -> dict:
    """读取指定工作表（为空则读取全部），返回 {工作表名: DataFrame}。"""
    check_excel_file(path)
    try:
        return pd.read_excel(path, sheet_name=list(sheet_names) if sheet_names else None)
    except ImportError as exc:
        raise _xls_error(exc) from exc


def read_csv_file(path, encoding=None, delimiter=",") -> pd.DataFrame:
    """读取 CSV 文件；未指定编码时依次尝试 utf-8-sig、gbk、utf-8。"""
    if not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径。")
    encodings = [encoding] if encoding else ["utf-8-sig", "gbk", "utf-8"]
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc, sep=delimiter)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别 CSV 文件编码，请检查文件或指定编码。")


def parse_metadata(df) -> pd.DataFrame:
    """解析数据元信息：字段名、数据类型、缺失情况等。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_field_type(series)],
            "是否分类字段": "是" if is_categorical_field(series) else "否",
            "原始类型": str(series.dtype),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)
