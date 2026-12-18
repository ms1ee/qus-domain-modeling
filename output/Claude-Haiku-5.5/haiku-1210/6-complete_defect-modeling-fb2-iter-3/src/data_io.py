"""数据导入与元数据解析模块。

负责 Excel 文件（.xlsx/.xls）的打开、工作表识别与选择、数据读取、
字段类型识别（数值型/分类型/日期型）、缺失率统计和数据预览。
"""
import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DATE_SAMPLE_SIZE = 50
DATE_PARSE_THRESHOLD = 0.9


class DataImportError(Exception):
    """数据导入相关错误。"""


@dataclass
class DataFile:
    """Excel 数据文件信息。"""
    file_path: str
    format: str
    sheet_count: int
    sheet_names: List[str] = field(default_factory=list)


@dataclass
class Worksheet:
    """工作表信息。"""
    name: str
    row_count: int = 0
    column_count: int = 0
    is_selected: bool = False


@dataclass
class FieldMeta:
    """字段元数据。"""
    name: str
    data_type: str
    missing_rate: float


def validate_file_path(path: str) -> str:
    """校验文件路径并返回绝对路径。"""
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned:
        raise DataImportError("文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise DataImportError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(cleaned)


def open_data_file(path: str) -> DataFile:
    """打开 Excel 文件并识别工作表数量与名称。"""
    abs_path = validate_file_path(path)
    ext = os.path.splitext(abs_path)[1].lower()
    try:
        with pd.ExcelFile(abs_path) as workbook:
            names = [str(n) for n in workbook.sheet_names]
    except ImportError as exc:
        raise DataImportError("读取 .xls 文件需要 xlrd 库（当前环境不可用），请转换为 .xlsx 格式。") from exc
    except Exception as exc:
        raise DataImportError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise DataImportError("该 Excel 文件不包含任何工作表。")
    return DataFile(file_path=abs_path, format=ext.lstrip("."),
                    sheet_count=len(names), sheet_names=names)


def parse_sheet_selection(text: str, sheet_names: List[str]) -> List[str]:
    """解析工作表选择输入（编号或名称，逗号分隔；all 表示全部）。"""
    text = text.strip()
    if not text:
        raise DataImportError("请输入要选择的工作表。")
    if text.lower() == "all" or text == "全部":
        return list(sheet_names)
    selected: List[str] = []
    for token in re.split(r"[，,\s]+", text):
        if not token:
            continue
        if token.isdigit():
            idx = int(token)
            if not 1 <= idx <= len(sheet_names):
                raise DataImportError(f"工作表编号超出范围：{token}")
            name = sheet_names[idx - 1]
        elif token in sheet_names:
            name = token
        else:
            raise DataImportError(f"工作表不存在：{token}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise DataImportError("未选择任何有效的工作表。")
    return selected


def read_worksheet(data_file: DataFile, sheet_name: str) -> pd.DataFrame:
    """读取单个工作表。"""
    if sheet_name not in data_file.sheet_names:
        raise DataImportError(f"工作表不存在：{sheet_name}")
    try:
        return pd.read_excel(data_file.file_path, sheet_name=sheet_name)
    except Exception as exc:
        raise DataImportError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc


def read_worksheets(data_file: DataFile, sheet_names: List[str]) -> Dict[str, pd.DataFrame]:
    """批量读取多个工作表。"""
    return {name: read_worksheet(data_file, name) for name in sheet_names}


def build_worksheet_info(name: str, df: pd.DataFrame, is_selected: bool = True) -> Worksheet:
    """根据数据构建工作表信息。"""
    return Worksheet(name=name, row_count=int(df.shape[0]),
                     column_count=int(df.shape[1]), is_selected=is_selected)


def infer_field_type(series: pd.Series) -> str:
    """识别字段类型：numerical（数值型）、date（日期型）、categorical（分类型）。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.head(DATE_SAMPLE_SIZE)
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().all():
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_THRESHOLD:
        return "date"
    return "categorical"


def columns_by_type(df: pd.DataFrame, data_type: str) -> list:
    """返回指定类型的字段名列表。"""
    return [col for col in df.columns if infer_field_type(df[col]) == data_type]


def get_field_metadata(df: pd.DataFrame) -> List[FieldMeta]:
    """获取字段名、数据类型和缺失率。"""
    total = len(df)
    result: List[FieldMeta] = []
    for col in df.columns:
        series = df[col]
        rate = float(series.isna().sum() / total) if total else 0.0
        result.append(FieldMeta(name=str(col), data_type=infer_field_type(series),
                                missing_rate=rate))
    return result


def preview_rows(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    """返回前 N 行数据预览。"""
    if not isinstance(rows, int) or rows <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows)
