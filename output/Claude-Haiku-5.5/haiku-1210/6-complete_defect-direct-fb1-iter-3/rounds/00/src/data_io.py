"""数据导入、工作表识别与元数据解析模块。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataImportError(Exception):
    """数据导入过程中的错误，消息为中文提示。"""


def normalize_path(raw):
    """去除路径两侧的空白与引号，并展开用户目录符号。"""
    path = raw.strip().strip('"').strip("'")
    return os.path.expanduser(path)


def validate_excel_path(path):
    """校验文件存在且为受支持的Excel格式。"""
    if not path or not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")


def _read_error(exc):
    if isinstance(exc, ImportError):
        return DataImportError("读取该文件需要额外的依赖库（.xls 需要 xlrd），请将文件另存为 .xlsx 格式后重试。")
    return DataImportError(f"无法读取Excel文件：{exc}")


def list_sheet_names(path):
    """返回Excel文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        xls = pd.ExcelFile(path)
    except Exception as exc:
        raise _read_error(exc) from exc
    try:
        return list(xls.sheet_names)
    finally:
        xls.close()


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    data = {}
    for name in sheet_names:
        try:
            data[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise _read_error(exc) from exc
    return data


def infer_column_type(series):
    """推断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().all():
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(non_null, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_metadata(df):
    """生成数据元信息表：字段名、数据类型、缺失数、缺失比例、唯一值数。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例", "唯一值数"])
