"""文件读写模块：Excel 工作簿解析、工作表读取、CSV 快照读写。"""
from __future__ import annotations

import os
from typing import Dict, List

import pandas as pd


def _engine_for(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return "openpyxl"
    if ext == ".xls":
        return "xlrd"
    raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")


def list_worksheets(path: str) -> List[str]:
    """识别工作簿中的工作表名称列表。"""
    engine = _engine_for(path)
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            return list(xls.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc


def load_worksheets(path: str, names: List[str]) -> Dict[str, pd.DataFrame]:
    """读取指定名称的工作表。"""
    engine = _engine_for(path)
    try:
        with pd.ExcelFile(path, engine=engine) as xls:
            return {name: xls.parse(name) for name in names}
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，或请将文件另存为 .xlsx 格式。") from exc
    except Exception as exc:
        raise ValueError(f"读取工作表失败：{exc}") from exc


def save_csv(df: pd.DataFrame, path: str) -> None:
    """保存为 CSV（UTF-8 with BOM，便于 Excel 打开）。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def load_csv(path: str) -> pd.DataFrame:
    """读取 CSV 快照。"""
    return pd.read_csv(path, encoding="utf-8-sig")
