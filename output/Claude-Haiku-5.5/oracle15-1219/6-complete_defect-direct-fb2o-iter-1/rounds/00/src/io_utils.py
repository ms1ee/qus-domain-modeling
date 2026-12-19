"""Excel 文件导入、工作表识别与数据元信息解析模块。"""
import os
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"


def validate_file_path(path):
    if not path:
        raise ValueError("文件路径不能为空")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")


def get_sheet_names(path):
    """返回 Excel 文件中的全部工作表名称列表。"""
    validate_file_path(path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取该文件缺少依赖（.xls 格式需要 xlrd 包）") from exc


def read_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    validate_file_path(path)
    if not sheet_names:
        raise ValueError("未指定任何工作表")
    return {name: pd.read_excel(path, sheet_name=name) for name in sheet_names}


def infer_column_type(series):
    """推断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_bool_dtype(series):
        return TYPE_CATEGORICAL
    if pd.api.types.is_numeric_dtype(series):
        return TYPE_NUMERIC
    if pd.api.types.is_datetime64_any_dtype(series):
        return TYPE_DATE
    non_null = series.dropna()
    if non_null.empty:
        return TYPE_CATEGORICAL
    sample = non_null.head(200)
    as_text = sample.astype(str).str.strip()
    if as_text.str.fullmatch(r"\d+").all():
        return TYPE_CATEGORICAL
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        ratio = float(parsed.notna().mean())
    except (ValueError, TypeError, OverflowError):
        ratio = 0.0
    return TYPE_DATE if ratio >= 0.9 else TYPE_CATEGORICAL


def build_metadata(df):
    """生成元信息表：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview(df, n=10):
    """返回前 n 行数据。"""
    if n < 1:
        raise ValueError("预览行数必须大于0")
    return df.head(n)
</parser_error>
