"""数据拆分与导出：按字段拆分、合法工作表名处理、Excel / CSV 导出。"""

import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def check_sheet_name(name):
    """检查取值能否直接作为 Excel 工作表名，返回 (是否合法, 说明)。"""
    text = str(name)
    if not text.strip():
        return False, "工作表名称不能为空。"
    if _INVALID_SHEET_CHARS.search(text):
        return False, "工作表名称不能包含字符 : \\ / ? * [ ]。"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"工作表名称不能超过 {MAX_SHEET_NAME_LENGTH} 个字符。"
    if text.startswith("'") or text.endswith("'"):
        return False, "工作表名称不能以单引号开头或结尾。"
    return True, "名称合法。"


def _unique_name(name, used, max_length):
    base = name[:max_length] or "未命名"
    candidate = base
    index = 2
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[: max_length - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def make_sheet_name(value, used):
    """将字段取值转换为合法且唯一的工作表名。used 为已使用名称集合（小写）。"""
    cleaned = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    return _unique_name(cleaned, used, MAX_SHEET_NAME_LENGTH)


def make_file_name(value, used=None):
    """将取值转换为合法且唯一的文件名（不含扩展名）。"""
    if used is None:
        used = set()
    cleaned = _INVALID_FILE_CHARS.sub("_", str(value)).strip().strip(".")
    return _unique_name(cleaned, used, 100)


def split_by_column(df, column):
    """按字段取值拆分数据集，返回 {取值标签: DataFrame}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    collected = {}
    for value, part in df.groupby(column, sort=False, dropna=False):
        label = "空值" if pd.isna(value) else str(value)
        collected.setdefault(label, []).append(part)
    return {label: pd.concat(parts).reset_index(drop=True)
            for label, parts in collected.items()}


def export_split_workbook(groups, path):
    """将每个分组写入同一个 Excel 工作簿的独立工作表（工作表名为合法取值）。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for label, part in groups.items():
            part.to_excel(writer, sheet_name=make_sheet_name(label, used), index=False)
    return os.path.abspath(path)


def export_split_files(groups, out_dir, file_format="xlsx", encoding="utf-8-sig", sep=","):
    """将每个分组导出为独立文件（xlsx 或 csv），返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    if file_format not in ("xlsx", "csv"):
        raise ValueError("文件格式必须为 xlsx 或 csv。")
    os.makedirs(out_dir, exist_ok=True)
    used = set()
    paths = []
    for label, part in groups.items():
        path = os.path.join(out_dir, f"{make_file_name(label, used)}.{file_format}")
        if file_format == "xlsx":
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                part.to_excel(writer, sheet_name=make_sheet_name(label, set()), index=False)
        else:
            part.to_csv(path, index=False, sep=sep, encoding=encoding)
        paths.append(os.path.abspath(path))
    return paths


def export_single_file(df, path, encoding="utf-8-sig", sep=","):
    """导出单个 DataFrame，格式由扩展名决定（.xlsx 或 .csv）。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    lowered = path.lower()
    if lowered.endswith(".xlsx"):
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name=make_sheet_name("数据", set()), index=False)
    elif lowered.endswith(".csv"):
        df.to_csv(path, index=False, sep=sep, encoding=encoding)
    else:
        raise ValueError("导出文件扩展名必须为 .xlsx 或 .csv。")
    return os.path.abspath(path)
