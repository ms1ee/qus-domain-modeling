"""数据导入、工作表识别与元数据解析模块。"""

import os
from typing import Dict, List

import pandas as pd

from src.utils import TYPE_LABELS, infer_column_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def _engine_for(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return "openpyxl" if ext == ".xlsx" else "xlrd"


def list_sheet_names(path: str) -> List[str]:
    """返回 Excel 文件中所有工作表名称。"""
    if not os.path.isfile(path):
        raise ValueError("文件不存在，请检查文件路径。")
    engine = _engine_for(path)
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库（当前环境不可用），"
                         "请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件: {exc}") from exc


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    engine = _engine_for(path)
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            for name in sheet_names:
                df = pd.read_excel(xls, sheet_name=name)
                df.columns = [str(c).strip() for c in df.columns]
                result[name] = df
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败: {exc}") from exc
    return result


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段名、数据类型、缺失数量与缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview_data(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 N 行数据。"""
    return df.head(n)
