"""数据导入模块：Excel 读取、工作表识别、元数据解析与数据预览。"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence

import pandas as pd

from .analysis import analysis_kind, classify_field_type

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


class DataImportError(Exception):
    """数据导入相关错误。"""


def normalize_path(raw: str) -> str:
    """去除首尾空白及成对引号。"""
    path = raw.strip()
    if len(path) >= 2 and path[0] == path[-1] and path[0] in ("'", '"'):
        path = path[1:-1].strip()
    return path


def validate_excel_path(raw: str) -> str:
    """校验 Excel 文件路径，返回绝对路径。"""
    path = normalize_path(raw)
    if not path:
        raise DataImportError("文件路径不能为空，请重新输入。")
    if not os.path.isfile(path):
        raise DataImportError(f"文件不存在：{path}")
    if os.path.splitext(path)[1].lower() not in SUPPORTED_EXTENSIONS:
        raise DataImportError("仅支持 .xlsx 或 .xls 格式的文件。")
    return os.path.abspath(path)


def _engine_for(path: str) -> Optional[str]:
    return "openpyxl" if path.lower().endswith(".xlsx") else None


def list_sheet_names(path: str) -> List[str]:
    """识别工作簿中的全部工作表名称。"""
    try:
        with pd.ExcelFile(path, engine=_engine_for(path)) as workbook:
            names = [str(n) for n in workbook.sheet_names]
    except ImportError as exc:
        raise DataImportError(
            "读取 .xls 文件需要 xlrd 库（当前环境不可用），请将文件另存为 .xlsx 格式后重试。"
        ) from exc
    except Exception as exc:
        raise DataImportError(f"读取工作簿失败：{exc}") from exc
    if not names:
        raise DataImportError("该工作簿中没有任何工作表。")
    return names


def read_sheets(path: str, sheet_names: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    result: Dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            df = pd.read_excel(path, sheet_name=name, engine=_engine_for(path))
        except ImportError as exc:
            raise DataImportError("读取 .xls 文件需要 xlrd 库，请将文件另存为 .xlsx 格式。") from exc
        except Exception as exc:
            raise DataImportError(f"读取工作表“{name}”失败：{exc}") from exc
        df.columns = [str(c) for c in df.columns]
        result[name] = df
    return result


def get_metadata(df: pd.DataFrame) -> List[dict]:
    """解析数据元信息：字段名、数据类型、统计类别、缺失比例。"""
    total = len(df)
    rows = []
    for column in df.columns:
        series = df[column]
        missing_ratio = float(series.isna().sum()) / total if total else 0.0
        rows.append({
            "field": str(column),
            "type": classify_field_type(series),
            "kind": analysis_kind(series),
            "missing_ratio": missing_ratio,
        })
    return rows


def preview_data(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """返回前 n 行数据用于预览。"""
    if n < 1:
        raise ValueError("预览行数必须为正整数。")
    return df.head(n)
