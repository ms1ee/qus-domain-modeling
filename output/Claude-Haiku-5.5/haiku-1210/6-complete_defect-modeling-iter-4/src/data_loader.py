"""Excel import, worksheet discovery, metadata parsing and preview."""
import os
import warnings
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class WorkbookInfo:
    file_name: str
    file_path: str
    format: str
    sheet_count: int
    imported_at: datetime


def validate_excel_path(path: str) -> str:
    """Validate that path exists and has a supported Excel extension."""
    if not path:
        raise ValueError("文件路径不能为空")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return path


def list_sheet_names(path: str) -> List[str]:
    """Return the names of all worksheets in the workbook."""
    validate_excel_path(path)
    with pd.ExcelFile(path) as workbook:
        return list(workbook.sheet_names)


def load_sheets(path: str, sheet_names: Optional[List[str]] = None) -> Tuple[WorkbookInfo, Dict[str, pd.DataFrame]]:
    """Load selected worksheets (all worksheets when sheet_names is empty)."""
    all_names = list_sheet_names(path)
    targets = list(sheet_names) if sheet_names else list(all_names)
    if not targets:
        raise ValueError("工作簿中没有可导入的工作表")
    unknown = [name for name in targets if name not in all_names]
    if unknown:
        raise KeyError(f"工作表不存在: {', '.join(unknown)}")
    data = pd.read_excel(path, sheet_name=targets)
    sheets = {name: data[name] for name in targets}
    info = WorkbookInfo(
        file_name=os.path.basename(path),
        file_path=os.path.abspath(path),
        format=os.path.splitext(path)[1].lower().lstrip("."),
        sheet_count=len(all_names),
        imported_at=datetime.now(),
    )
    return info, sheets


def detect_field_type(series: pd.Series) -> str:
    """Classify a field as "numerical", "categorical" or "date"."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        numeric = pd.to_numeric(sample, errors="coerce")
        if numeric.notna().all():
            return "numerical"
        dates = pd.to_datetime(sample.astype(str), errors="coerce")
        if dates.notna().all():
            return "date"
    return "categorical"


def build_metadata(df: pd.DataFrame) -> dict:
    """Metadata profile: field count, generation time and per-field type and missing rate."""
    fields = []
    for column in df.columns:
        series = df[column]
        missing_rate = float(series.isna().mean()) if len(df) else 0.0
        fields.append({
            "name": str(column),
            "dataType": detect_field_type(series),
            "missingRate": missing_rate,
        })
    return {"fieldCount": len(fields), "generatedAt": datetime.now(), "fields": fields}


def preview(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    """Return the first `rows` rows of df."""
    if rows <= 0:
        raise ValueError("预览行数必须为正整数")
    return df.head(rows)
