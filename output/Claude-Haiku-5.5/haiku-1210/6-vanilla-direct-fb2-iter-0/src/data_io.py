"""数据导入与元数据解析模块：读取 Excel 工作表、解析字段类型与缺失情况、数据预览。"""
from __future__ import annotations

import datetime as dt
import os

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
XLS_HINT = "读取 .xls 文件需要安装 xlrd 库；也可以将文件另存为 .xlsx 格式后重新导入。"


def validate_file_path(path: str) -> str:
    """校验 Excel 文件路径是否存在且格式受支持，返回绝对路径。"""
    if path is None or not str(path).strip():
        raise ValueError("文件路径不能为空。")
    cleaned = str(path).strip().strip('"').strip("'")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"文件不存在：{cleaned}")
    if os.path.splitext(cleaned)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(cleaned)


def list_sheet_names(path: str) -> list[str]:
    """返回 Excel 文件中的全部工作表名称。"""
    path = validate_file_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError(XLS_HINT) from exc
    if not names:
        raise ValueError("该 Excel 文件中没有工作表。")
    return names


def read_sheets(path: str, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    path = validate_file_path(path)
    if not sheet_names:
        raise ValueError("请至少选择一个工作表。")
    try:
        frames = pd.read_excel(path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise RuntimeError(XLS_HINT) from exc
    return {name: frames[name] for name in sheet_names}


def column_type(series: pd.Series) -> str:
    """判断字段类型：数值 / 分类 / 日期。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    non_null = series.dropna()
    if not non_null.empty and all(isinstance(x, (dt.date, dt.datetime)) for x in non_null.head(200)):
        return "日期"
    return "分类"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据元数据表：字段名、数据类型、非空数、缺失数、缺失比例、唯一值数。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = (missing / total * 100) if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio:.2f}%",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例", "唯一值数"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
