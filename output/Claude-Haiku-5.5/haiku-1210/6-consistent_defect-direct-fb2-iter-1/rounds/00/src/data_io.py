"""数据导入、元数据解析与数据预览模块。"""

import os
import re
import warnings

import pandas as pd

EXCEL_EXTENSIONS = (".xlsx", ".xls")
CSV_EXTENSIONS = (".csv",)
DATE_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")
TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


class DataLoadError(Exception):
    """数据读取失败时抛出的异常。"""


def check_excel_path(path):
    """检查 Excel 文件路径是否存在且格式正确。"""
    if not os.path.isfile(path):
        raise DataLoadError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in EXCEL_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    check_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise DataLoadError(f"读取该文件缺少必要的依赖库：{exc}") from exc
    except Exception as exc:
        raise DataLoadError(f"无法解析Excel文件：{exc}") from exc


def read_excel_sheets(path, sheet_names=None):
    """读取指定工作表（为 None 时读取全部），返回 {工作表名: DataFrame}。"""
    available = list_sheet_names(path)
    targets = list(available) if sheet_names is None else list(sheet_names)
    if not targets:
        raise DataLoadError("未选择任何工作表。")
    result = {}
    for name in targets:
        if name not in available:
            raise DataLoadError(f"工作表不存在：{name}")
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise DataLoadError(f"读取工作表“{name}”失败：{exc}") from exc
    return result


def detect_column_type(series):
    """识别字段类型：numerical（数值型）、date（日期型）、text（文本型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    sample = non_null.astype(str).str.strip().head(200)
    if sample.str.match(DATE_PATTERN).mean() < 0.8:
        return "text"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return "date" if parsed.notna().mean() >= 0.8 else "text"


def build_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失数量与比例等。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[detect_column_type(series)],
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": (missing / total) if total else 0.0,
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def preview_data(df, n=10):
    """返回前 n 行数据。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)


def save_table_file(df, path):
    """按扩展名将表格保存为 .xlsx 或 .csv 文件。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False)
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式。")


def load_table_file(path):
    """读取 .xlsx 或 .csv 文件为 DataFrame。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if ext == ".xlsx":
        return pd.read_excel(path)
    raise ValueError("仅支持读取 .xlsx 或 .csv 格式的文件。")
