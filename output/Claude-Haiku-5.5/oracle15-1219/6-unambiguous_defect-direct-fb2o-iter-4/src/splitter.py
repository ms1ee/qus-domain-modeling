"""数据拆分与导出：按字段拆分、合法工作表名与文件名处理、Excel 与 CSV 导出。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_SHEET_ILLEGAL = re.compile(r"[\\/*?:\[\]]")
_FILE_ILLEGAL = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED_SHEET_NAMES = {"history"}


def split_by_column(df: pd.DataFrame, column) -> dict[str, pd.DataFrame]:
    """按字段的不同取值拆分数据集，返回 {取值字符串: 子数据集}。"""
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    groups: dict[str, pd.DataFrame] = {}
    for value, group in df.groupby(column, dropna=False, sort=False):
        key = "缺失值" if pd.isna(value) else str(value)
        while key in groups:
            key = f"{key}_"
        groups[key] = group.reset_index(drop=True)
    return groups


def sanitize_sheet_name(name, existing: Iterable[str] = ()) -> str:
    """将任意文本转换为合法的 Excel 工作表名（≤31 字符，不含 \\ / ? * [ ] :，且唯一）。"""
    cleaned = _SHEET_ILLEGAL.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    if cleaned.lower() in _RESERVED_SHEET_NAMES:
        cleaned = f"{cleaned}_"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    taken = {s.lower() for s in existing}
    candidate = cleaned
    idx = 1
    while candidate.lower() in taken:
        suffix = f"_{idx}"
        candidate = cleaned[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    return candidate


def sanitize_filename(name) -> str:
    """将任意文本转换为合法的文件名主干。"""
    cleaned = _FILE_ILLEGAL.sub("_", str(name)).strip(" .")
    return cleaned[:100] if cleaned else "未命名"


def _unique_path(directory: Path, stem: str, suffix: str, used: set[str]) -> Path:
    candidate = f"{stem}{suffix}"
    idx = 1
    while candidate.lower() in used:
        candidate = f"{stem}_{idx}{suffix}"
        idx += 1
    used.add(candidate.lower())
    return directory / candidate


def export_excel_separate_files(groups: dict[str, pd.DataFrame], directory) -> list[Path]:
    """每个分组输出一个独立 Excel 文件；文件名与工作表名均使用合法化后的分组值。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    used: set[str] = set()
    for key, group in groups.items():
        path = _unique_path(target_dir, sanitize_filename(key), ".xlsx", used)
        sheet = sanitize_sheet_name(key)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            group.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_excel_multi_sheets(groups: dict[str, pd.DataFrame], path) -> Path:
    """所有分组输出到同一个 Excel 文件的不同工作表中。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    used: list[str] = []
    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for key, group in groups.items():
            sheet = sanitize_sheet_name(key, used)
            used.append(sheet)
            group.to_excel(writer, sheet_name=sheet, index=False)
    return target


def export_csv_files(groups: dict[str, pd.DataFrame], directory, sep: str = ",",
                     encoding: str = "utf-8-sig") -> list[Path]:
    """批量导出 CSV 文件，每个分组一个文件。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    used: set[str] = set()
    for key, group in groups.items():
        path = _unique_path(target_dir, sanitize_filename(key), ".csv", used)
        group.to_csv(path, sep=sep, encoding=encoding, index=False)
        paths.append(path)
    return paths
