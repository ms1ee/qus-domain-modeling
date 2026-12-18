"""Excel import, worksheet discovery and field metadata parsing."""

import os
import warnings
from dataclasses import dataclass, field as dc_field

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class ExcelFile:
    file_path: str
    format: str
    sheet_count: int
    sheet_names: list = dc_field(default_factory=list)


@dataclass
class Worksheet:
    name: str
    row_count: int
    column_count: int


@dataclass
class Field:
    name: str
    data_type: str
    missing_ratio: float


def open_excel_file(file_path):
    """Open an Excel workbook and discover its worksheets (count and names)."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"文件不存在：{file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(file_path) as workbook:
            names = [str(n) for n in workbook.sheet_names]
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"无法打开 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("该 Excel 文件中没有工作表。")
    return ExcelFile(file_path=file_path, format=ext.lstrip("."), sheet_count=len(names), sheet_names=names)


def read_worksheet(file_path, sheet_name):
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ImportError("读取该文件需要额外的 Excel 引擎（.xls 需要 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 {sheet_name} 失败：{exc}") from exc


def read_worksheets(file_path, sheet_names):
    """Batch import: returns {sheet_name: DataFrame}."""
    return {name: read_worksheet(file_path, name) for name in sheet_names}


def get_worksheet_info(name, df):
    return Worksheet(name=str(name), row_count=int(len(df)), column_count=int(df.shape[1]))


def infer_data_type(series):
    """Return 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    values = series.dropna()
    if values.empty:
        return "categorical"
    as_text = values.head(200).astype(str).str.strip()
    if pd.to_numeric(as_text, errors="coerce").notna().mean() >= 0.9:
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(as_text, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_field_metadata(df):
    """Return a list of Field objects: name, data type and missing ratio."""
    total = len(df)
    fields = []
    for col in df.columns:
        ratio = float(df[col].isna().sum() / total) if total else 0.0
        fields.append(Field(name=str(col), data_type=infer_data_type(df[col]), missing_ratio=round(ratio, 4)))
    return fields


def get_metadata_table(df):
    rows = [
        {
            "字段名": f.name,
            "数据类型": DATA_TYPE_LABELS[f.data_type],
            "缺失比例": f"{f.missing_ratio:.2%}",
        }
        for f in get_field_metadata(df)
    ]
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失比例"])


def preview_data(df, n):
    """Return the first n rows of the data."""
    return df.head(int(n))
