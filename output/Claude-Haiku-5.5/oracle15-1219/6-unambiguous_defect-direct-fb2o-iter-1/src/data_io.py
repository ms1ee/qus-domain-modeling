"""Excel 数据导入与元数据解析模块。"""
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
TYPE_NUMERIC = "数值型"
TYPE_CATEGORICAL = "分类型"
TYPE_DATE = "日期型"
DEFAULT_PREVIEW_ROWS = 5


def validate_file_path(file_path):
    """校验 Excel 文件路径，返回绝对路径。"""
    if file_path is None or not str(file_path).strip():
        raise ValueError("文件路径不能为空。")
    path = os.path.abspath(os.path.expanduser(str(file_path).strip().strip('"')))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}。")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def list_sheet_names(file_path):
    """返回 Excel 文件中的所有工作表名称。"""
    path = validate_file_path(file_path)
    try:
        with pd.ExcelFile(path) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，或将文件另存为 .xlsx 格式。") from exc


def parse_sheet_selection(raw, names):
    """解析用户输入的工作表选择（编号、名称、多个用逗号分隔、all 表示全部）。"""
    text = (raw or "").strip()
    if not text:
        raise ValueError("请输入要导入的工作表编号。")
    if text.lower() == "all":
        return list(names)
    selected = []
    for token in re.split(r"[,，\s]+", text):
        if not token:
            continue
        if token in names:
            name = token
        elif token.isdigit():
            index = int(token)
            if not 1 <= index <= len(names):
                raise ValueError(f"工作表编号超出范围：{token}。")
            name = names[index - 1]
        else:
            raise ValueError(f"工作表不存在：{token}。")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("请至少选择一个工作表。")
    return selected


def read_sheets(file_path, sheet_names=None):
    """读取指定工作表（默认全部），返回 {工作表名: DataFrame}。"""
    path = validate_file_path(file_path)
    names = list_sheet_names(path)
    if sheet_names is None:
        sheet_names = names
    invalid = [s for s in sheet_names if s not in names]
    if invalid:
        raise ValueError(f"工作表不存在：{', '.join(map(str, invalid))}。")
    try:
        with pd.ExcelFile(path) as xls:
            return {s: pd.read_excel(xls, sheet_name=s) for s in sheet_names}
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，或将文件另存为 .xlsx 格式。") from exc


def infer_field_type(series):
    """判断字段类型：数值型 / 分类型 / 日期型。"""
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
    numeric_ratio = pd.to_numeric(sample, errors="coerce").notna().mean()
    if numeric_ratio >= 0.95:
        return TYPE_NUMERIC
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample.astype(str), errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return TYPE_DATE
    except (ValueError, TypeError, OverflowError):
        pass
    return TYPE_CATEGORICAL


def get_metadata(df):
    """返回字段元数据表：字段名、数据类型、存储类型、缺失比例。"""
    rows = []
    total = len(df)
    for col in df.columns:
        series = df[col]
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "字段名": str(col),
            "数据类型": infer_field_type(series),
            "存储类型": str(series.dtype),
            "缺失比例": missing_ratio,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "存储类型", "缺失比例"])


def preview(df, n=DEFAULT_PREVIEW_ROWS):
    """返回前 n 行数据预览。"""
    if not isinstance(n, int) or n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
