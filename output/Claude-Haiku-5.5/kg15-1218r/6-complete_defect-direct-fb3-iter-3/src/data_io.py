"""数据导入与元数据解析模块。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path):
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）。") from exc


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise ImportError("读取 .xls 文件需要安装 xlrd 库（pip install xlrd）。") from exc
    return result


def classify_column(series):
    """将字段划分为 数值型 / 日期型 / 分类型。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类型"
    if pd.api.types.is_numeric_dtype(series):
        return "数值型"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期型"
    non_null = series.dropna()
    if non_null.empty:
        return "分类型"
    sample = non_null.astype(str).head(200)
    looks_like_date = sample.str.contains(r"[-/年.]", regex=True).mean() >= 0.9
    if not looks_like_date:
        return "分类型"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return "日期型"
    return "分类型"


def get_metadata(df):
    """生成字段元数据表：字段名、数据类型、缺失情况等。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": classify_column(series),
            "原始dtype": str(series.dtype),
            "非空数量": total - missing,
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
            "唯一值数量": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)


def preview(df, n=5):
    """返回前 n 行数据。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
