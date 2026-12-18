"""数据导入与元数据解析模块：工作表识别、字段类型推断、缺失统计与数据预览。"""
import datetime as dt
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_PATTERN = re.compile(r"^[+-]?\d+(\.\d+)?$")
TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


class DataLoadError(Exception):
    """数据导入相关错误，消息为中文提示。"""


def check_file(path):
    """校验文件路径与扩展名。"""
    if not path or not os.path.isfile(path):
        raise DataLoadError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataLoadError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    check_file(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise DataLoadError(f"缺少读取Excel所需的依赖库：{exc}")
    except Exception as exc:
        raise DataLoadError(f"无法读取Excel文件：{exc}")


def load_sheets(path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    names = list_sheets(path)
    if sheet_names is None:
        sheet_names = names
    if not sheet_names:
        raise DataLoadError("未选择任何工作表。")
    invalid = [n for n in sheet_names if n not in names]
    if invalid:
        raise DataLoadError(f"工作表不存在：{', '.join(str(i) for i in invalid)}")
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except Exception as exc:
            raise DataLoadError(f"读取工作表 '{name}' 失败：{exc}")
    return result


def infer_column_type(series):
    """推断字段类型：'numerical' / 'categorical' / 'date'。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if non_null.map(lambda v: isinstance(v, (dt.date, dt.datetime))).all():
        return "date"
    text = non_null.astype(str).str.strip()
    if pd.to_numeric(text, errors="coerce").notna().all():
        return "numerical"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(text.head(200), errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "categorical"


def get_metadata(df):
    """返回数据元信息表：字段名、数据类型、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(df[col])],
            "缺失数": missing,
            "缺失比例": f"{missing / total:.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失数", "缺失比例"])


def preview_data(df, n=10):
    """返回前 n 行数据。"""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
