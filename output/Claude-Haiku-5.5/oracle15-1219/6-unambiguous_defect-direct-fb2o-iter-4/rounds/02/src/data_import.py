"""数据导入与元数据解析（不含交互逻辑）。"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from . import config
from .analysis import TYPE_LABELS, infer_column_type


def _ensure_excel_file(path: str | Path) -> Path:
    target = Path(path)
    if target.suffix.lower() not in config.SUPPORTED_EXCEL_SUFFIXES:
        raise ValueError("仅支持 .xlsx 或 .xls 格式的文件。")
    if not target.is_file():
        raise ValueError(f"文件不存在：{target}")
    return target


def list_sheet_names(path: str | Path) -> list[str]:
    """自动识别 Excel 文件中的工作表名称列表。"""
    target = _ensure_excel_file(path)
    if target.suffix.lower() == ".xlsx":
        workbook = load_workbook(target, read_only=True, data_only=True)
        try:
            return list(workbook.sheetnames)
        finally:
            workbook.close()
    try:
        with pd.ExcelFile(target) as excel:
            return list(excel.sheet_names)
    except ImportError as exc:
        raise ValueError("读取 .xls 文件需要安装 xlrd 库，请使用 .xlsx 格式文件。") from exc


def read_sheets(path: str | Path, sheet_names: list[str]) -> dict[str, pd.DataFrame]:
    """读取指定的一个或多个工作表。"""
    target = _ensure_excel_file(path)
    datasets: dict[str, pd.DataFrame] = {}
    for name in sheet_names:
        try:
            datasets[name] = pd.read_excel(target, sheet_name=name)
        except ImportError as exc:
            raise ValueError("读取 .xls 文件需要安装 xlrd 库，请使用 .xlsx 格式文件。") from exc
    return datasets


def parse_sheet_selection(text: str, sheets: list[str]) -> list[str]:
    """解析工作表选择输入：编号、名称、多个用逗号分隔，或 all 表示全部。"""
    raw = text.strip()
    if not raw:
        raise ValueError("请输入工作表编号或名称。")
    if raw.lower() == "all":
        return list(sheets)
    tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
    chosen: list[str] = []
    for token in tokens:
        if token in sheets:
            name = token
        elif token.isdigit():
            idx = int(token)
            if not 1 <= idx <= len(sheets):
                raise ValueError(f"工作表编号超出范围：{token}（共 {len(sheets)} 个）。")
            name = sheets[idx - 1]
        else:
            raise ValueError(f"找不到工作表：{token}")
        if name not in chosen:
            chosen.append(name)
    return chosen


def build_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """生成元数据：字段名、数据类型、非空数、缺失数、缺失比例。"""
    total = int(len(df))
    rows = []
    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        rows.append({
            "字段名": str(col),
            "数据类型": TYPE_LABELS[infer_column_type(series)],
            "非空记录数": total - missing,
            "缺失记录数": missing,
            "缺失比例": f"{(missing / total):.2%}" if total else "0.00%",
        })
    return pd.DataFrame(rows, columns=["字段名", "数据类型", "非空记录数", "缺失记录数", "缺失比例"])
