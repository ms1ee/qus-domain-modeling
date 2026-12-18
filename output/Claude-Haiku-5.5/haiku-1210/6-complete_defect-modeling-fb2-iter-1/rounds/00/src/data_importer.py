"""数据导入模块：Excel文件校验、工作表识别与加载、元数据解析与数据预览。"""
import os

import pandas as pd

from analysis import CATEGORICAL, DATE, NUMERICAL, detect_field_type

EXCEL_EXTENSIONS = (".xlsx", ".xls")
TYPE_LABELS = {
    NUMERICAL: "数值型",
    CATEGORICAL: "分类型",
    DATE: "日期型",
}


def validate_excel_path(path: str) -> str:
    cleaned = path.strip().strip('"')
    if not os.path.isfile(cleaned):
        raise ValueError(f"文件不存在：{cleaned}")
    if os.path.splitext(cleaned)[1].lower() not in EXCEL_EXTENSIONS:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件")
    return os.path.abspath(cleaned)


def list_sheet_names(path: str) -> list:
    try:
        with pd.ExcelFile(path) as workbook:
            return [str(name) for name in workbook.sheet_names]
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库") from exc
    except Exception as exc:
        raise ValueError(f"无法读取Excel文件：{exc}") from exc


def load_sheets(path: str, sheet_names) -> dict:
    result = {}
    for name in sheet_names:
        try:
            result[name] = pd.read_excel(path, sheet_name=name)
        except ImportError as exc:
            raise ValueError("读取 .xls 文件需要安装 xlrd 库") from exc
        except Exception as exc:
            raise ValueError(f"读取工作表 '{name}' 失败：{exc}") from exc
    return result


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """解析字段名称、数据类型（数值/分类/日期）与缺失值比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing_rate = float(series.isna().mean()) if total else 0.0
        rows.append({
            "字段名": str(column),
            "数据类型": TYPE_LABELS[detect_field_type(series)],
            "缺失率": f"{missing_rate:.2%}",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "缺失率"])


def preview(df: pd.DataFrame, rows: int) -> pd.DataFrame:
    return df.head(rows)
