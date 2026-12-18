"""数据导入与元数据解析模块：Excel 读取、工作表识别、字段类型与缺失比例解析、数据预览。"""
import os
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10
DATE_SAMPLE_SIZE = 200
DATE_PARSE_RATIO = 0.9


def validate_file_path(path):
    """校验文件路径是否存在且为支持的 Excel 格式，返回绝对路径。"""
    path = str(path).strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def _read_error(exc):
    if isinstance(exc, ImportError):
        return RuntimeError("读取 Excel 文件所需的依赖库缺失（读取 .xls 需要安装 xlrd）。")
    return ValueError(f"无法读取 Excel 文件：{exc}")


def list_sheets(path):
    """返回文件中所有工作表名称列表。"""
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except Exception as exc:
        raise _read_error(exc) from exc


def load_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    try:
        with pd.ExcelFile(path) as xls:
            return {name: pd.read_excel(xls, sheet_name=name) for name in sheet_names}
    except Exception as exc:
        raise _read_error(exc) from exc


def classify_column(series):
    """判断字段类型：numerical（数值）、date（日期）或 text（文本）。"""
    if ptypes.is_bool_dtype(series):
        return "text"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    sample = non_null.astype(str).head(DATE_SAMPLE_SIZE)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= DATE_PARSE_RATIO:
        return "date"
    return "text"


def get_metadata(df):
    """生成数据元信息表：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": {"numerical": "数值型", "date": "日期型", "text": "文本型"}[classify_column(series)],
            "非空记录数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio:.2f}%",
        })
    return pd.DataFrame(rows)


def preview_data(df, n=DEFAULT_PREVIEW_ROWS):
    """返回前 n 行数据预览。"""
    if n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
