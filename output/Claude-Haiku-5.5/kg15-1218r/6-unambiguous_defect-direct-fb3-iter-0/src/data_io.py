"""数据导入与导出：Excel 工作表读取、元信息解析、预览与文件输出。"""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

import exporter

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> None:
    """校验 Excel 文件路径是否存在且格式受支持。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")


def list_sheets(path: str) -> list:
    """返回 Excel 文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库 (pip install xlrd)") from exc
    except Exception as exc:
        raise ValueError(f"无法打开文件: {exc}") from exc
    names = list(excel.sheet_names)
    excel.close()
    return names


def read_sheets(path: str, sheet_names: list) -> dict:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    frames = pd.read_excel(path, sheet_name=list(sheet_names))
    return {name: frames[name] for name in sheet_names}


def infer_column_type(series: pd.Series) -> str:
    """判断字段类型：数值型 / 日期型 / 分类型。"""
    if ptypes.is_bool_dtype(series):
        return "分类型"
    if ptypes.is_numeric_dtype(series):
        return "数值型"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期型"
    values = series.dropna()
    if values.empty:
        return "分类型"
    sample = values.astype(str).head(100)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return "分类型"
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据元信息：字段名、数据类型、非空数、缺失数与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(df[col]),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例(%)": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例(%)"])


def preview_data(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据。"""
    return df.head(n)


def export_excel(sheets: dict, path: str) -> str:
    """将多个工作表写入一个 Excel 文件，工作表名称自动合法化。"""
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=exporter.sanitize_sheet_name(name, used), index=False)
    return path


def export_csv(df: pd.DataFrame, path: str, encoding: str = "utf-8-sig", sep: str = ",") -> str:
    """将 DataFrame 导出为 CSV 文件。"""
    if not path.lower().endswith(".csv"):
        path = path + ".csv"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, encoding=encoding, sep=sep)
    return path
