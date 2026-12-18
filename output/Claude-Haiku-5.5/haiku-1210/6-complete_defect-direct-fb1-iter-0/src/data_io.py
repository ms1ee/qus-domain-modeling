"""Excel 数据导入、元数据解析与数据预览模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERIC = "数值"
CATEGORICAL = "分类"
DATE = "日期"


class DataImportError(Exception):
    """数据导入过程中的可预期错误（附带中文提示信息）。"""


def validate_excel_path(path):
    """校验 Excel 文件路径，返回规范化后的绝对路径。"""
    if path is None or not str(path).strip():
        raise DataImportError("文件路径不能为空。")
    cleaned = os.path.expanduser(str(path).strip().strip('"').strip("'"))
    if not os.path.isfile(cleaned):
        raise DataImportError(f"文件不存在：{cleaned}")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(cleaned)


def _dependency_hint():
    return (
        "读取该文件缺少依赖库。.xls 格式需要 xlrd，本工具仅依赖 "
        "pandas/numpy/openpyxl，请将文件另存为 .xlsx 格式后重试。"
    )


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    cleaned = validate_excel_path(path)
    try:
        with pd.ExcelFile(cleaned) as excel:
            return list(excel.sheet_names)
    except ImportError as exc:
        raise DataImportError(_dependency_hint()) from exc
    except Exception as exc:  # noqa: BLE001
        raise DataImportError(f"无法读取 Excel 文件：{exc}") from exc


def read_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    cleaned = validate_excel_path(path)
    names = list(sheet_names) if sheet_names else list_sheet_names(cleaned)
    if not names:
        raise DataImportError("未选择任何工作表。")
    result = {}
    for name in names:
        try:
            df = pd.read_excel(cleaned, sheet_name=name)
        except ImportError as exc:
            raise DataImportError(_dependency_hint()) from exc
        except Exception as exc:  # noqa: BLE001
            raise DataImportError(f"读取工作表『{name}』失败：{exc}") from exc
        df = df.dropna(how="all").dropna(axis=1, how="all")
        df.columns = [str(c).strip() for c in df.columns]
        result[str(name)] = df.reset_index(drop=True)
    return result


def infer_column_type(series):
    """判断字段类型：数值 / 分类 / 日期。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return CATEGORICAL
    sample = non_null.head(200)
    try:
        numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
        if numeric_ratio >= 1.0:
            return NUMERIC
    except Exception:  # noqa: BLE001
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return DATE
    except Exception:  # noqa: BLE001
        pass
    return CATEGORICAL


def get_metadata(df):
    """返回字段元数据表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total if total else 0.0
        rows.append({
            "字段名": col,
            "数据类型": infer_column_type(series),
            "缺失数": missing,
            "缺失比例": ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def dataset_overview(df):
    """返回数据集概览文本。"""
    return f"共 {df.shape[0]} 行 × {df.shape[1]} 列"


def preview(df, n=5):
    """返回前 n 行数据。"""
    return df.head(int(n))
