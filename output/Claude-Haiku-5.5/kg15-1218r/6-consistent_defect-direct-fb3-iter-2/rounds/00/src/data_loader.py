"""Excel 数据读取、工作表解析与元数据生成模块。"""

import os
import re

import pandas as pd

import data_processor as dp

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")
_TYPE_LABELS = {"numerical": "数值型", "text": "文本型", "date": "日期型"}


def check_excel_path(path):
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式文件。")
    return ext


def _engine_for(path):
    ext = check_excel_path(path)
    if ext == ".xls":
        try:
            import xlrd  # noqa: F401
        except ImportError as exc:
            raise ValueError("读取 .xls 文件需要安装 xlrd 库；请将文件另存为 .xlsx 后重试。") from exc
        return "xlrd"
    return "openpyxl"


def list_sheet_names(path):
    """返回文件中全部工作表名称（自动识别工作表数量与名称）。"""
    engine = _engine_for(path)
    with pd.ExcelFile(path, engine=engine) as workbook:
        return list(workbook.sheet_names)


def parse_sheet_selection(text, sheet_names):
    """解析工作表选择输入：'1,3' 表示第 1、3 个工作表，'all' 表示全部。"""
    text = text.strip()
    if not text:
        raise ValueError("请输入工作表编号。")
    if text.lower() in ("all", "全部"):
        return list(sheet_names)
    chosen = []
    for token in re.split(r"[,，\s]+", text):
        if not token:
            continue
        if not token.isdigit():
            raise ValueError(f"无效的工作表编号: {token}")
        index = int(token)
        if not 1 <= index <= len(sheet_names):
            raise ValueError(f"工作表编号超出范围: {index}")
        name = sheet_names[index - 1]
        if name not in chosen:
            chosen.append(name)
    if not chosen:
        raise ValueError("未选择任何工作表。")
    return chosen


def load_sheets(path, sheet_names):
    """读取指定工作表，返回 {工作表名: DataFrame}。自动去除全空行与全空列。"""
    engine = _engine_for(path)
    workbook = {}
    for name in sheet_names:
        frame = pd.read_excel(path, sheet_name=name, engine=engine)
        frame = frame.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
        workbook[name] = frame
    return workbook


def get_metadata(df):
    """生成元数据表：字段名、数据类型、是否分类字段、唯一值数、缺失数量与缺失比例。"""
    rows = []
    for column in df.columns:
        series = df[column]
        data_type = dp.field_data_type(series)
        distinct = int(series.nunique(dropna=True))
        if data_type == "numerical":
            field_role = "分类字段" if distinct <= dp.CATEGORY_MAX_DISTINCT else "数值字段"
        elif data_type == "date":
            field_role = "日期字段"
        else:
            field_role = "文本字段"
        rows.append({
            "字段名": column,
            "数据类型": _TYPE_LABELS[data_type],
            "字段角色": field_role,
            "pandas类型": str(series.dtype),
            "唯一值数": distinct,
            "缺失数量": int(series.isna().sum()),
            "缺失比例": round(float(series.isna().mean()), 4) if len(series) else 0.0,
        })
    return pd.DataFrame(rows)
