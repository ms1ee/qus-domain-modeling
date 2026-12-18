"""Excel 数据读取、工作表识别与元数据解析。"""

import os
import warnings
from typing import Dict, List, Optional

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataImportError(Exception):
    """数据导入相关错误，消息为面向用户的中文提示。"""


def validate_excel_path(path: str) -> str:
    path = path.strip().strip('"').strip("'")
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def list_sheet_names(path: str) -> List[str]:
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataImportError("读取该文件缺少依赖库（.xls 需要 xlrd）。请将文件另存为 .xlsx 后重试。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取 Excel 文件：{exc}") from exc


def load_sheets(path: str, sheet_names: Optional[List[str]] = None) -> Dict[str, pd.DataFrame]:
    all_names = list_sheet_names(path)
    targets = list(all_names) if sheet_names is None else list(sheet_names)
    unknown = [n for n in targets if n not in all_names]
    if unknown:
        raise DataImportError(f"工作表不存在：{', '.join(unknown)}")
    result: Dict[str, pd.DataFrame] = {}
    try:
        with pd.ExcelFile(path) as xls:
            for name in targets:
                df = xls.parse(sheet_name=name)
                df.columns = [str(c).strip() for c in df.columns]
                result[name] = df
    except ImportError as exc:
        raise DataImportError("读取该文件缺少依赖库（.xls 需要 xlrd）。请另存为 .xlsx 后重试。") from exc
    except DataImportError:
        raise
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return result


def detect_column_type(series: pd.Series) -> str:
    """识别字段类型：数值 / 日期 / 分类。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    values = series.dropna()
    if values.empty:
        return "分类"
    sample = values.head(200)
    numeric_ratio = 0.0
    date_ratio = 0.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            numeric_ratio = float(pd.to_numeric(sample, errors="coerce").notna().mean())
        except Exception:
            numeric_ratio = 0.0
        if numeric_ratio >= 0.95:
            return "数值"
        try:
            date_ratio = float(pd.to_datetime(sample.astype(str), errors="coerce").notna().mean())
        except Exception:
            date_ratio = 0.0
    if date_ratio >= 0.95:
        return "日期"
    return "分类"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": col,
            "数据类型": detect_column_type(series),
            "存储类型": str(series.dtype),
            "缺失数量": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "存储类型", "缺失数量", "缺失比例", "唯一值数量"])


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
