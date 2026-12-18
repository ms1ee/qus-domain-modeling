"""数据导入与元信息解析。"""
import os
import re
import warnings

import pandas as pd
from pandas.api import types as ptypes

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")

_DATE_PATTERNS = [
    re.compile(r"^\d{4}[-/.年]\d{1,2}([-/.月]\d{1,2})?"),
    re.compile(r"^\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}$"),
]


def validate_excel_path(path):
    """校验 Excel 文件路径，返回规范化后的路径。"""
    if path is None:
        raise ValueError("文件路径不能为空。")
    text = str(path).strip().strip('"').strip("'")
    if not text:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(text):
        raise FileNotFoundError(f"文件不存在：{text}")
    ext = os.path.splitext(text)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return text


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    path = validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，可将文件另存为 .xlsx 后再导入。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("该文件中没有工作表。")
    return names


def read_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    path = validate_excel_path(path)
    all_names = list_sheet_names(path)
    if sheet_names is None:
        names = all_names
    else:
        names = list(sheet_names)
        if not names:
            raise ValueError("请至少选择一个工作表。")
        unknown = [n for n in names if n not in all_names]
        if unknown:
            raise ValueError(f"工作表不存在：{'、'.join(map(str, unknown))}")
    try:
        data = pd.read_excel(path, sheet_name=names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，可将文件另存为 .xlsx 后再导入。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in names}


def infer_column_type(series):
    """判断字段类型：数值 / 日期 / 分类。"""
    if ptypes.is_bool_dtype(series):
        return "分类"
    if ptypes.is_numeric_dtype(series):
        return "数值"
    if ptypes.is_datetime64_any_dtype(series):
        return "日期"
    clean = series.dropna()
    if clean.empty:
        return "分类"
    sample = clean.astype(str).str.strip().head(200)
    matched = sample.map(lambda t: any(p.match(t) for p in _DATE_PATTERNS)).mean()
    if matched >= 0.9:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return "日期"
    return "分类"


def get_metadata(df):
    """生成数据元信息表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "缺失数": missing,
            "缺失比例": f"{ratio:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview_data(df, n=5):
    """返回前 n 行数据。"""
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
