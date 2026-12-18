"""数据导入、元信息解析与预览模块。"""

import os
import warnings
from typing import Dict, List

import pandas as pd

TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"
SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path: str) -> None:
    """校验 Excel 文件路径是否存在且格式受支持。"""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path: str) -> List[str]:
    """返回 Excel 文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 后再导入。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def read_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的多个工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in sheet_names:
                df = pd.read_excel(xls, sheet_name=name)
                df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
                df.columns = [str(c) for c in df.columns]
                result[name] = df
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 后再导入。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return result


def infer_field_type(series: pd.Series) -> str:
    """推断字段类型：数值型、分类型或日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return TYPE_DATE
    return TYPE_CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元信息表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rate = missing / total if total else 0.0
        rows.append(
            {
                "字段名": str(col),
                "数据类型": infer_field_type(series),
                "存储类型": str(series.dtype),
                "缺失数": missing,
                "缺失比例": f"{rate:.2%}",
            }
        )
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "存储类型", "缺失数", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须大于 0。")
    return df.head(n)
