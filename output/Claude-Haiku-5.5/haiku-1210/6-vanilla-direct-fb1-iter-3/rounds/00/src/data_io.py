"""Excel 数据读取、元数据解析与数据预览。"""
import os
import warnings

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def check_excel_file(path: str) -> None:
    """校验文件是否存在且为支持的 Excel 格式。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if not path.lower().endswith(SUPPORTED_EXTENSIONS):
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")


def list_sheet_names(path: str) -> list:
    """返回 Excel 文件中所有工作表名称。"""
    check_excel_file(path)
    try:
        with pd.ExcelFile(path) as xf:
            return list(xf.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要 xlrd 库，或请将文件另存为 .xlsx 格式") from exc


def load_sheets(path: str, sheet_names: list) -> dict:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    check_excel_file(path)
    if not sheet_names:
        raise ValueError("未指定要导入的工作表")
    result = {}
    try:
        with pd.ExcelFile(path) as xf:
            for name in sheet_names:
                result[name] = xf.parse(name)
    except ImportError as exc:
        raise RuntimeError("读取 .xls 文件需要 xlrd 库，或请将文件另存为 .xlsx 格式") from exc
    return result


def classify_column(series: pd.Series) -> str:
    """判断字段类型：数值型 / 日期型 / 分类型。"""
    if is_numeric_dtype(series):
        return "数值型"
    if is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.head(200)
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return "数值型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        date_ratio = pd.to_datetime(sample.astype(str), errors="coerce").notna().mean()
    if date_ratio >= 0.9:
        return "日期型"
    return "分类型"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据元信息表：字段名、数据类型、非空/缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": classify_column(series),
            "存储类型": str(series.dtype),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": f"{ratio * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "存储类型", "非空数量", "缺失数量", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数")
    return df.head(n)
