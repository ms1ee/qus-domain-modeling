"""数据导入、元数据解析与结果文件读写模块。"""

import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def check_excel_file(path):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("文件不存在，请检查路径是否正确。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheets(path):
    """返回 Excel 文件中全部工作表名称列表。"""
    check_excel_file(path)
    try:
        with pd.ExcelFile(path) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise RuntimeError(f"读取该文件缺少必要的依赖库：{exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(path, sheet_names):
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    check_excel_file(path)
    available = list_sheets(path)
    unique_names = []
    for name in sheet_names:
        if name not in available:
            raise ValueError(f"工作表不存在：{name}")
        if name not in unique_names:
            unique_names.append(name)
    if not unique_names:
        raise ValueError("请至少选择一个工作表。")
    try:
        data = pd.read_excel(path, sheet_name=unique_names)
    except Exception as exc:
        raise RuntimeError(f"读取工作表失败：{exc}") from exc
    return {name: data[name] for name in unique_names}


def _numeric_ratio(series):
    try:
        return float(pd.to_numeric(series, errors="coerce").notna().mean())
    except (TypeError, ValueError):
        return 0.0


def _looks_like_date(series):
    sample = series.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except Exception:
            return False
    return float(parsed.notna().mean()) >= 0.9


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    if _numeric_ratio(non_null) >= 0.95:
        return TYPE_NUMERIC
    if _looks_like_date(non_null):
        return TYPE_DATE
    return TYPE_CATEGORICAL


def describe_metadata(df):
    """返回数据元数据表：字段名、数据类型、非空数、缺失数、缺失比例、唯一值数。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": (missing / total) if total else 0.0,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def save_dataframe(df, path):
    """保存 DataFrame 为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 文件。")
    return path


def load_dataframe(path):
    """读取 .xlsx 或 .csv 结果文件为 DataFrame。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("结果文件不存在，请检查路径。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    raise ValueError("仅支持读取 .xlsx、.xls 或 .csv 文件。")
