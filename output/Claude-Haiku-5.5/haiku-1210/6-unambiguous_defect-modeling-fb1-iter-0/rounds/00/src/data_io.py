"""数据导入与元数据解析模块。"""
import os
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {"numeric": "数值型", "categorical": "分类型", "date": "日期型"}


class DataIOError(Exception):
    """数据读写相关错误。"""


def check_excel_file(path):
    """校验 Excel 文件路径与扩展名。"""
    if not path or not os.path.isfile(path):
        raise DataIOError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DataIOError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    check_excel_file(path)
    try:
        excel = pd.ExcelFile(path)
    except ImportError as exc:
        raise DataIOError(
            f"缺少读取该格式所需的依赖库（{exc}）。.xls 文件需要 xlrd 支持，可另存为 .xlsx 后重试。"
        )
    except Exception as exc:
        raise DataIOError(f"无法打开文件：{exc}")
    try:
        names = list(excel.sheet_names)
    finally:
        excel.close()
    if not names:
        raise DataIOError("该文件不包含任何工作表。")
    return names


def read_sheets(path, sheet_names):
    """批量读取指定工作表，返回 {工作表名: DataFrame}。"""
    check_excel_file(path)
    datasets = {}
    for name in sheet_names:
        try:
            datasets[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise DataIOError(f"缺少读取依赖库（{exc}），.xls 文件需要 xlrd 支持。")
        except Exception as exc:
            raise DataIOError(f"读取工作表“{name}”失败：{exc}")
    return datasets


def _looks_like_date(series):
    """判断文本字段是否大部分可解析为日期。"""
    sample = series.dropna().astype(str).head(100)
    if sample.empty:
        return False
    if sample.str.fullmatch(r"[-+]?\d+(\.\d+)?").all():
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except Exception:
            return False
    return bool(parsed.notna().mean() >= 0.9)


def classify_column(series):
    """识别字段类型：numeric / categorical / date。"""
    if is_bool_dtype(series):
        return "categorical"
    if is_numeric_dtype(series):
        return "numeric"
    if is_datetime64_any_dtype(series):
        return "date"
    if series.dropna().empty:
        return "categorical"
    if _looks_like_date(series):
        return "date"
    return "categorical"


def get_metadata(df):
    """解析数据元信息：字段名、数据类型、缺失数量与缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        kind = classify_column(series)
        rows.append({
            "field": str(col),
            "data_type": kind,
            "type_label": TYPE_LABELS[kind],
            "missing_count": missing,
            "missing_ratio": (missing / total) if total else 0.0,
            "unique_count": int(series.nunique(dropna=True)),
        })
    return rows


def preview_data(df, n=10):
    """返回前 n 行数据用于预览。"""
    return df.head(n)


def save_dataframe(df, path):
    """按扩展名保存为 xlsx 或 csv。"""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式。")


def load_dataframe(path):
    """读取由 save_dataframe 保存的结果文件。"""
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        raise DataIOError(f"结果文件不存在：{path}")
    try:
        if ext == ".csv":
            return pd.read_csv(path, encoding="utf-8-sig")
        if ext in SUPPORTED_EXTENSIONS:
            return pd.read_excel(path)
    except Exception as exc:
        raise DataIOError(f"读取结果文件失败：{exc}")
    raise DataIOError("不支持的结果文件格式。")
