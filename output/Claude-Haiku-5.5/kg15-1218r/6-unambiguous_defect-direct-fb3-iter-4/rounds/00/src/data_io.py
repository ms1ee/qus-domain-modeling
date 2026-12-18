"""Excel 数据导入、工作表解析与元数据生成模块。"""

import os
import re
import warnings
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> None:
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx/.xls 格式的文件")


def list_sheet_names(path: str) -> List[str]:
    """返回 Excel 文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）") from exc


def parse_sheet_selection(raw: str, names: List[str]) -> List[str]:
    """解析工作表选择输入：支持 all、编号、名称，逗号分隔。"""
    text = raw.strip()
    if text.lower() in ("all", "全部"):
        return list(names)
    selected: List[str] = []
    for token in re.split(r"[,，]", text):
        token = token.strip()
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit():
            idx = int(token)
            if not 1 <= idx <= len(names):
                raise ValueError(f"工作表编号超出范围：{token}")
            name = names[idx - 1]
        else:
            raise ValueError(f"工作表不存在：{token}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("未选择任何工作表")
    return selected


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    validate_excel_path(path)
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                result[name] = pd.read_excel(xls, sheet_name=name)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）") from exc
    return result


def numeric_columns(df: pd.DataFrame) -> List[str]:
    return [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    values = series.dropna()
    if values.empty:
        return "分类型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            pd.to_numeric(values)
            return "数值型"
        except (ValueError, TypeError):
            pass
        parsed = pd.to_datetime(values.astype(str), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成元数据表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    return df.head(n)
