"""Excel import, sheet detection and metadata parsing."""

import os
import re
from typing import Dict, List, Optional, Sequence

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
CATEGORY_THRESHOLD = 10
DATE_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")


class DataImportError(Exception):
    """Raised for file or sheet import problems (message is shown in Chinese)."""


def validate_file_path(path: str) -> str:
    if not path:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    extension = os.path.splitext(path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheet_names(path: str) -> List[str]:
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise DataImportError(f"读取该文件缺少必要的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取Excel文件：{exc}") from exc


def read_sheets(path: str, sheet_names: Optional[Sequence[str]] = None) -> Dict[str, pd.DataFrame]:
    """Read the given worksheets (all worksheets when sheet_names is None)."""
    available = list_sheet_names(path)
    if sheet_names is None:
        targets = list(available)
    else:
        targets = list(sheet_names)
        unknown = [name for name in targets if name not in available]
        if unknown:
            raise DataImportError(f"工作表不存在：{', '.join(unknown)}")
    if not targets:
        raise DataImportError("未选择任何工作表。")
    try:
        frames = pd.read_excel(path, sheet_name=targets)
    except Exception as exc:
        raise DataImportError(f"读取工作表失败：{exc}") from exc
    return {name: frames[name] for name in targets}


def classify_column(series: pd.Series) -> str:
    """Return the data type label: 数值 / 文本 / 日期."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    if pd.api.types.is_bool_dtype(series):
        return "文本"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    non_null = series.dropna()
    if non_null.empty:
        return "文本"
    sample = non_null.astype(str).str.strip().head(50)
    if sample.str.match(DATE_PATTERN).all():
        try:
            pd.to_datetime(sample)
            return "日期"
        except (ValueError, TypeError):
            pass
    if pd.to_numeric(sample, errors="coerce").notna().all():
        return "数值"
    return "文本"


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Metadata table: field name, data type, distinct count, missing count/ratio, categorical flag."""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        kind = classify_column(series)
        missing = int(series.isna().sum())
        unique = int(series.nunique(dropna=True))
        is_categorical = "是" if kind == "数值" and unique <= CATEGORY_THRESHOLD else "否"
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": kind,
            "唯一值数量": unique,
            "缺失数量": missing,
            "缺失比例": f"{ratio:.2f}%",
            "是否分类字段": is_categorical,
        })
    return pd.DataFrame(rows)


def preview(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return df.head(n)
