"""Excel/CSV 读写、工作表管理、字段元信息解析与数据预览。"""

import codecs
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def validate_excel_file(path):
    """校验 Excel 文件路径与格式。"""
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_worksheets(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    validate_excel_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式后重试。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def load_worksheets(path, sheet_names=None):
    """读取指定工作表（为空则读取全部），返回 {工作表名: DataFrame}。"""
    names = list_worksheets(path)
    targets = list(sheet_names) if sheet_names else names
    missing = [n for n in targets if n not in names]
    if missing:
        raise ValueError("工作表不存在：" + "、".join(str(m) for m in missing))
    result = {}
    with pd.ExcelFile(path) as xls:
        for name in targets:
            result[name] = xls.parse(sheet_name=name)
    return result


def _try_parse_dates(series):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return pd.to_datetime(series.astype(str), errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return None


def infer_field_type(series):
    """推断字段类型：numerical（数值型）/ categorical（分类型）/ date（日期型）。"""
    if ptypes.is_bool_dtype(series):
        return "categorical"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    valid = series.dropna()
    if valid.empty:
        return "categorical"
    parsed = _try_parse_dates(valid.head(100))
    if parsed is not None and parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_field_metadata(df):
    """返回字段元信息列表：name、dataType、missingValueProportion。"""
    total = len(df)
    metadata = []
    for col in df.columns:
        series = df[col]
        missing = float(series.isna().mean()) if total else 0.0
        metadata.append({
            "name": str(col),
            "dataType": infer_field_type(series),
            "missingValueProportion": missing,
        })
    return metadata


def preview_data(df, n=10):
    """返回前 n 行数据用于预览。"""
    return df.head(n)


def validate_encoding(encoding):
    """校验编码名称是否有效。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def sanitize_sheet_name(value, existing=()):
    """将任意取值转换为合法的 Excel 工作表名（长度不超过31，去除非法字符，保证唯一）。"""
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    name = name[:31]
    taken = {str(e).lower() for e in existing} | {"history"}
    candidate = name
    index = 1
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = name[: 31 - len(suffix)] + suffix
        index += 1
    return candidate


def _ensure_parent_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def export_csv(df, path, delimiter=",", encoding="utf-8"):
    """导出 CSV 文件。"""
    validate_encoding(encoding)
    _ensure_parent_dir(path)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_excel(sheets, path):
    """将 {工作表名: DataFrame} 写入同一个 Excel 文件，工作表名自动合法化。"""
    if not sheets:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    used = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            sheet = sanitize_sheet_name(name, used)
            used.append(sheet)
            df.to_excel(writer, sheet_name=sheet, index=False)
    return path
