"""Excel 数据读取、工作表识别、字段类型推断、元数据解析与数据预览。"""

import os
import warnings
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def validate_excel_path(path: str) -> str:
    """校验 Excel 文件路径，返回绝对路径。"""
    path = path.strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> List[str]:
    """识别 Excel 文件中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise RuntimeError("读取该文件需要额外依赖（.xls 需要 xlrd 库）。"
                           "请安装 xlrd，或将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise RuntimeError(f"无法打开 Excel 文件：{exc}") from exc
    if not names:
        raise RuntimeError("该文件中没有工作表。")
    return names


def load_worksheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的工作表，字段名统一转为去除首尾空格的字符串。"""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        df = pd.read_excel(path, sheet_name=name)
        df.columns = [str(c).strip() for c in df.columns]
        result[name] = df
    return result


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值型、分类型或日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    sample = series.dropna().astype(str).head(200)
    if sample.empty:
        return TYPE_CATEGORICAL
    if pd.to_numeric(sample, errors="coerce").notna().mean() >= 0.9:
        return TYPE_NUMERIC
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据元数据：字段名、数据类型、缺失数、缺失比例、唯一值数量。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": infer_column_type(series),
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例", "唯一值数"])


def preview_data(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据。"""
    return df.head(n)
