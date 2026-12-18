"""数据导入、工作表识别、元数据解析、数据预览与 Excel 导出。"""

import datetime as dt
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

NUMERICAL = "numerical"
CATEGORICAL = "categorical"
DATE = "date"

TYPE_LABELS = {NUMERICAL: "数值型", CATEGORICAL: "分类型", DATE: "日期型"}

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_DATE_PATTERN = re.compile(
    r"^\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"
)


class DataImportError(Exception):
    """数据导入或导出失败时抛出的异常。"""


def check_file(path):
    """校验文件是否存在且为受支持的 Excel 格式。"""
    if not path or not os.path.isfile(path):
        raise DataImportError("文件不存在，请检查路径：%s" % path)
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataImportError("不支持的文件格式，仅支持 .xlsx 与 .xls 文件")


def list_worksheets(path):
    """返回工作簿中所有工作表名称列表。"""
    check_file(path)
    try:
        excel = pd.ExcelFile(path)
        return [str(name) for name in excel.sheet_names]
    except Exception as exc:
        raise DataImportError("无法读取工作簿（%s）" % exc)


def load_worksheet(path, sheet_name):
    """读取单个工作表为 DataFrame。"""
    check_file(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except Exception as exc:
        raise DataImportError("读取工作表“%s”失败（%s）" % (sheet_name, exc))
    df.columns = [str(c) for c in df.columns]
    return df


def load_worksheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: load_worksheet(path, name) for name in sheet_names}


def _looks_like_date_text(sample):
    return all(_DATE_PATTERN.match(str(v)) for v in sample)


def infer_field_type(series):
    """推断字段的数据类型：numerical / categorical / date。"""
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return NUMERICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE
    values = series.dropna()
    if values.empty:
        return CATEGORICAL
    sample = values.head(200).tolist()
    if all(isinstance(v, (dt.datetime, dt.date)) for v in sample):
        return DATE
    text_sample = [str(v) for v in sample]
    try:
        pd.to_numeric(pd.Series(text_sample))
        return NUMERICAL
    except (ValueError, TypeError):
        pass
    if _looks_like_date_text(text_sample):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(pd.Series(text_sample), errors="coerce")
            if parsed.notna().all():
                return DATE
        except (ValueError, TypeError):
            pass
    return CATEGORICAL


def field_metadata(df):
    """解析字段元数据：字段名、数据类型、缺失数与缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rate = missing / total if total else 0.0
        rows.append({
            "name": str(col),
            "dataType": infer_field_type(series),
            "missingCount": missing,
            "missingRate": round(rate, 4),
        })
    return rows


def preview(df, n=10):
    """返回前 n 行数据用于预览。"""
    return df.head(int(n))


def sanitize_sheet_name(name, existing=()):
    """将任意文本转换为合法的 Excel 工作表名（不超过 31 字符，且不重复）。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    text = text[:31] or "Sheet"
    taken = {str(e).lower() for e in existing}
    candidate = text
    index = 1
    while candidate.lower() in taken:
        index += 1
        suffix = "_%d" % index
        candidate = text[:31 - len(suffix)] + suffix
    return candidate


def write_excel(path, sheets):
    """将 {工作表名: DataFrame} 写入 Excel 文件并返回路径。"""
    if not sheets:
        raise DataImportError("没有可导出的数据")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            used = []
            for name, df in sheets.items():
                sheet = sanitize_sheet_name(name, used)
                used.append(sheet)
                df.to_excel(writer, sheet_name=sheet, index=False)
    except Exception as exc:
        raise DataImportError("写入 Excel 失败（%s）" % exc)
    return path
