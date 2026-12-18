"""Excel 文件导入、工作表识别与元数据解析。"""
from __future__ import annotations

import os
import warnings
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

TYPE_LABELS = {
    NUMERICAL: "数值型",
    CATEGORICAL: "分类型",
    DATE: "日期型",
}


def validate_excel_path(path: str) -> str:
    """校验 Excel 路径，返回绝对路径。"""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> List[str]:
    """识别工作簿中的全部工作表名称。"""
    abs_path = validate_excel_path(path)
    try:
        with pd.ExcelFile(abs_path) as xls:
            return [str(name) for name in xls.sheet_names]
    except ImportError as exc:
        raise ImportError("读取该文件需要额外依赖（.xls 需要 xlrd 库），请安装后重试。") from exc
    except Exception as exc:  # 文件损坏等情况
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def load_sheets(path: str, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    abs_path = validate_excel_path(path)
    if not sheet_names:
        raise ValueError("未选择任何工作表。")
    try:
        data = pd.read_excel(abs_path, sheet_name=list(sheet_names))
    except ImportError as exc:
        raise ImportError("读取该文件需要额外依赖（.xls 需要 xlrd 库），请安装后重试。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in sheet_names}


def infer_data_type(series: pd.Series) -> str:
    """推断字段类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.8:
        return DATE
    return CATEGORICAL


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成字段元数据表：字段名、数据类型、缺失率。"""
    rows = []
    for col in df.columns:
        series = df[col]
        dtype = infer_data_type(series)
        rate = float(series.isna().mean()) if len(series) else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[dtype],
            "缺失率": f"{rate * 100:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])


def preview_rows(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """返回前 n 行数据。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
