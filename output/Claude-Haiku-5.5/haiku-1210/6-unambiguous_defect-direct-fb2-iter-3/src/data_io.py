"""Excel 数据导入、元数据解析与数据预览模块。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERICAL = "数值型"
CATEGORICAL = "分类型"
DATE = "日期型"


def validate_file_path(path: str) -> None:
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path: str) -> list:
    """返回 Excel 文件中的所有工作表名称。"""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise RuntimeError("读取该文件所需的引擎库缺失（.xls 需要 xlrd），"
                           "请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def read_sheets(path: str, sheet_names: list) -> dict:
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    validate_file_path(path)
    result = {}
    for name in sheet_names:
        frame = pd.read_excel(path, sheet_name=name)
        frame.columns = [str(col) for col in frame.columns]
        result[name] = frame
    return result


def infer_column_type(series: pd.Series) -> str:
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    values = series.dropna()
    if values.empty:
        return CATEGORICAL
    sample = values.head(50)
    try:
        pd.to_numeric(sample)
        return NUMERICAL
    except (ValueError, TypeError):
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce")
        if parsed.notna().all():
            return DATE
    except (ValueError, TypeError):
        pass
    return CATEGORICAL


def get_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """返回每个字段的元数据：字段名、存储类型、推断类型、缺失数与缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "field": str(column),
            "dtype": str(series.dtype),
            "inferred_type": infer_column_type(series),
            "missing_count": missing,
            "missing_ratio": round(missing / total * 100, 2) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["field", "dtype", "inferred_type",
                                       "missing_count", "missing_ratio"])
