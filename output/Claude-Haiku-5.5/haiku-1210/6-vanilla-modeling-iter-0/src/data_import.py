"""Excel import, worksheet discovery, field metadata and data preview."""

import os
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class WorksheetInfo:
    name: str
    row_count: int
    column_count: int
    selected_for_import: bool = False


@dataclass
class ExcelWorkbook:
    file_path: str
    file_format: str
    imported_at: datetime
    worksheet_count: int
    worksheets: List[WorksheetInfo]
    data: Dict[str, pd.DataFrame] = field(default_factory=dict)


@dataclass
class FieldMetadata:
    name: str
    data_type: str
    missing_value_proportion: float


def open_workbook(file_path: str) -> ExcelWorkbook:
    """Open an Excel file and read every worksheet, recording names and sizes."""
    if not os.path.isfile(file_path):
        raise ValueError("文件不存在，请检查路径。")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    data: Dict[str, pd.DataFrame] = {}
    infos: List[WorksheetInfo] = []
    try:
        with pd.ExcelFile(file_path) as excel:
            names = list(excel.sheet_names)
            for name in names:
                df = excel.parse(sheet_name=name)
                data[name] = df
                infos.append(WorksheetInfo(name, int(df.shape[0]), int(df.shape[1])))
    except ImportError as exc:
        raise ValueError(f"缺少读取该格式所需的依赖库：{exc}") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc
    if not infos:
        raise ValueError("该Excel文件中没有任何工作表。")
    return ExcelWorkbook(
        file_path=file_path,
        file_format=ext.lstrip("."),
        imported_at=datetime.now(),
        worksheet_count=len(infos),
        worksheets=infos,
        data=data,
    )


def _looks_like_date(sample: pd.Series) -> bool:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        return bool(parsed.notna().all())
    except Exception:
        return False


def detect_field_type(series: pd.Series) -> str:
    """Classify a field as 'numerical', 'date' or 'categorical'."""
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    sample = non_null.astype(str).head(100)
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    if _looks_like_date(sample):
        return "date"
    return "categorical"


def get_field_metadata(df: pd.DataFrame) -> List[FieldMetadata]:
    """Return field names, data types and missing-value proportions."""
    total = len(df)
    result: List[FieldMetadata] = []
    for name in df.columns:
        series = df[name]
        missing = float(series.isna().sum()) / total if total else 0.0
        result.append(FieldMetadata(str(name), detect_field_type(series), missing))
    return result


def preview_data(df: pd.DataFrame, rows: int = 10) -> pd.DataFrame:
    """Return the first `rows` rows of the dataset."""
    if rows < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
