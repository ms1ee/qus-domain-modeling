"""Excel 导入、工作表识别、字段类型与元数据解析。"""
import os
import re
import warnings

import pandas as pd

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
NUMERIC_TYPE = "数值型"
CATEGORICAL_TYPE = "分类型"
DATE_TYPE = "日期型"

_DATE_HINT_PATTERN = r"\d{4}[-/.年]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
_XLRD_HINT = "读取 .xls 文件需要安装 xlrd 库（当前环境未提供）。请将文件另存为 .xlsx 后重试。"


def validate_excel_path(path):
    """校验文件存在且扩展名受支持。"""
    if not path:
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def _engine_for(path):
    return "openpyxl" if path.lower().endswith(".xlsx") else "xlrd"


def list_sheet_names(path):
    """返回 Excel 文件中的所有工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            return list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError(_XLRD_HINT) from exc


def load_sheets(path, sheet_names=None):
    """读取指定工作表（None 表示全部），返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            available = list(workbook.sheet_names)
            targets = available if sheet_names is None else list(sheet_names)
            missing = [n for n in targets if n not in available]
            if missing:
                raise ValueError("工作表不存在：" + "、".join(missing))
            result = {}
            for name in targets:
                frame = workbook.parse(sheet_name=name)
                frame.columns = [str(c).strip() for c in frame.columns]
                result[name] = frame
            return result
    except ImportError as exc:
        raise ImportError(_XLRD_HINT) from exc


def infer_column_type(series):
    """判断字段类型：数值型 / 分类型 / 日期型。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return DATE_TYPE
    if pd.api.types.is_bool_dtype(series):
        return CATEGORICAL_TYPE
    if pd.api.types.is_numeric_dtype(series):
        return NUMERIC_TYPE
    non_null = series.dropna().astype(str).str.strip()
    if non_null.empty:
        return CATEGORICAL_TYPE
    sample = non_null.head(200)
    hinted = sample.str.contains(_DATE_HINT_PATTERN, regex=True)
    if hinted.mean() < 0.9:
        return CATEGORICAL_TYPE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.9:
        return DATE_TYPE
    return CATEGORICAL_TYPE


def build_metadata(df):
    """生成字段元数据表：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = len(df)
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        ratio = missing / total * 100 if total else 0.0
        rows.append({
            "字段名": col,
            "数据类型": infer_column_type(series),
            "非空数": total - missing,
            "缺失数": missing,
            "缺失比例": f"{ratio:.2f}%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数", "缺失数", "缺失比例"])


def preview_data(df, n=10):
    """返回前 n 行数据。"""
    return df.head(n)
