"""Excel 数据导入、工作簿/工作表信息解析、字段元信息与数据预览。"""
import os
import warnings
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_FORMATS = {".xlsx": "xlsx", ".xls": "xls"}
DATA_TYPE_LABELS = {"numerical": "数值型", "categorical": "分类型", "date": "日期型"}


@dataclass
class Workbook:
    """工作簿信息。"""
    file_name: str
    file_path: str
    format: str
    sheet_count: int
    sheet_names: list = field(default_factory=list)


def open_workbook(path):
    """打开 Excel 工作簿并解析工作表数量与名称。"""
    path = os.path.abspath(os.path.expanduser(str(path).strip().strip('"')))
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_FORMATS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    try:
        with pd.ExcelFile(path) as xls:
            names = list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取该文件缺少解析库（.xls 需要安装 xlrd）。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc
    if not names:
        raise ValueError("工作簿中没有工作表。")
    return Workbook(os.path.basename(path), path, SUPPORTED_FORMATS[ext], len(names), names)


def read_sheet(path, sheet_name):
    """读取指定工作表，去除全空行。"""
    try:
        df = pd.read_excel(path, sheet_name=sheet_name)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表 '{sheet_name}' 失败：{exc}") from exc
    df = df.dropna(how="all").reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise ValueError(f"工作表 '{sheet_name}' 没有有效数据。")
    return df


def read_sheets(path, sheet_names):
    """批量读取多个工作表，返回 {工作表名: DataFrame}。"""
    return {name: read_sheet(path, name) for name in sheet_names}


def infer_data_type(series):
    """推断字段类型：numerical（数值型）、categorical（分类型）、date（日期型）。"""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(200)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
        ratio = float(parsed.notna().mean())
    except Exception:
        ratio = 0.0
    return "date" if ratio >= 0.9 else "categorical"


def columns_of_type(df, *types):
    """返回指定类型的字段名列表。"""
    return [c for c in df.columns if infer_data_type(df[c]) in types]


def describe_fields(df):
    """生成字段元信息表：字段名、数据类型、缺失率。"""
    total = len(df)
    rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        rate = missing / total if total else 0.0
        rows.append({
            "字段名": col,
            "数据类型": DATA_TYPE_LABELS[infer_data_type(df[col])],
            "缺失率": f"{rate:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])


def preview(df, rows_to_show):
    """返回前 N 行数据用于预览。"""
    if not isinstance(rows_to_show, int) or rows_to_show <= 0:
        raise ValueError("预览行数必须为正整数。")
    return df.head(rows_to_show)
