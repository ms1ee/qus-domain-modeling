"""数据导入与元数据解析：读取 Excel 工作表、识别字段类型、统计缺失比例。"""

import os
import re

import pandas as pd

from analysis import is_numerical_column

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
DEFAULT_PREVIEW_ROWS = 10

_DATE_PATTERN = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")


def validate_file_path(path):
    """校验 Excel 文件路径与格式，返回规范化后的路径。"""
    cleaned = path.strip().strip('"').strip("'").strip()
    if not cleaned:
        raise ValueError("文件路径不能为空。")
    ext = os.path.splitext(cleaned)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的文件格式，仅支持 .xlsx 和 .xls 文件。")
    if not os.path.isfile(cleaned):
        raise FileNotFoundError(f"文件不存在：{cleaned}")
    return cleaned


def list_sheet_names(path):
    """识别 Excel 文件中的工作表数量与名称。"""
    try:
        with pd.ExcelFile(path) as workbook:
            names = list(workbook.sheet_names)
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    if not names:
        raise ValueError("该文件中没有任何工作表。")
    return names


def load_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。"""
    try:
        return {name: pd.read_excel(path, sheet_name=name) for name in sheet_names}
    except ImportError as exc:
        raise ImportError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc


def detect_column_type(series):
    """识别字段数据类型：数值 / 日期 / 文本。"""
    non_null = series.dropna()
    if pd.api.types.is_bool_dtype(series):
        return "文本"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    if non_null.empty:
        return "文本"
    sample = non_null.astype(str).head(50)
    if all(_DATE_PATTERN.match(v.strip()) for v in sample):
        return "日期"
    return "文本"


def dataset_missing_ratio(df):
    """数据集整体缺失值比例（缺失单元格数 / 总单元格数）。"""
    total = df.size
    if total == 0:
        return 0.0
    return float(df.isna().sum().sum()) / total


def build_metadata(df):
    """生成字段元数据表：字段名、数据类型、分析类别、唯一值数。"""
    rows = []
    for col in df.columns:
        series = df[col]
        data_type = detect_column_type(series)
        if data_type == "数值":
            category = "数值型(连续)" if is_numerical_column(series) else "数值型(分类)"
        elif data_type == "日期":
            category = "日期型"
        else:
            category = "文本型(非分类)"
        rows.append({
            "字段名": col,
            "数据类型": data_type,
            "分析类别": category,
            "唯一值数": int(series.nunique(dropna=True)),
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "分析类别", "唯一值数"])
</replace>
