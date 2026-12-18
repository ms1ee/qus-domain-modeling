"""数据导入与元数据解析模块：Excel 读取、工作表识别、数据类型推断。"""

import os
import warnings

import pandas as pd

EXCEL_EXTENSIONS = (".xlsx", ".xls")


def validate_excel_path(path) -> str:
    """校验文件路径存在且为 .xlsx/.xls 格式。"""
    if not path or not str(path).strip():
        raise ValueError("文件路径不能为空。")
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    return path


def _engine_for(path):
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_worksheets(path) -> list:
    """识别 Excel 文件中的全部工作表名称。"""
    validate_excel_path(path)
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            return list(workbook.sheet_names)
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库（不在允许的依赖范围内），请将文件另存为 .xlsx 格式。")
    except Exception as exc:
        raise ValueError(f"无法读取文件：{exc}")


def read_worksheets(path, sheet_names) -> dict:
    """读取指定的一个或多个工作表，返回 {工作表名: DataFrame}。"""
    validate_excel_path(path)
    names = list(sheet_names)
    if not names:
        raise ValueError("请至少选择一个工作表。")
    try:
        data = pd.read_excel(path, sheet_name=names, engine=_engine_for(path))
    except ImportError:
        raise ValueError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式。")
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}")
    return {name: data[name] for name in names}


def infer_data_type(series) -> str:
    """推断字段数据类型：数值 / 分类 / 日期。"""
    if pd.api.types.is_bool_dtype(series):
        return "分类"
    if pd.api.types.is_numeric_dtype(series):
        return "数值"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "日期"
    sample = series.dropna().head(100)
    if sample.empty:
        return "分类"
    text = sample.astype(str).str.strip()
    if text.str.fullmatch(r"[-+]?\d+(\.\d+)?").all():
        return "数值"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(text, errors="coerce")
    if parsed.notna().mean() >= 0.8:
        return "日期"
    return "分类"


def get_metadata(df) -> pd.DataFrame:
    """解析数据元信息：字段名、数据类型、非空数量、缺失率。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(column),
            "数据类型": infer_data_type(series),
            "非空数量": total - missing,
            "缺失率": missing / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空数量", "缺失率"])
