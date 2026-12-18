"""数据拆分与导出模块：按分类字段拆分，输出独立 Excel 文件。"""

import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]')


def is_legal_sheet_name(name):
    """检查字段值是否可直接作为 Excel 工作表名。"""
    text = str(name)
    return (
        0 < len(text) <= MAX_SHEET_NAME_LENGTH
        and not _INVALID_SHEET_CHARS.search(text)
        and not text.startswith("'")
        and not text.endswith("'")
    )


def sanitize_sheet_name(name):
    """将任意字段值转换为合法的工作表名。"""
    text = _INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    return text[:MAX_SHEET_NAME_LENGTH]


def _unique_names(names, max_length):
    result = []
    seen = set()
    for name in names:
        base = name[:max_length]
        candidate = base
        index = 1
        while candidate.lower() in seen:
            suffix = f"_{index}"
            candidate = base[: max_length - len(suffix)] + suffix
            index += 1
        seen.add(candidate.lower())
        result.append(candidate)
    return result


def split_by_column(df, column):
    """按字段值拆分数据，返回 {字段值字符串: DataFrame}，忽略缺失值。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    subset = df.dropna(subset=[column])
    groups = {}
    for value, group in subset.groupby(column, sort=False):
        groups[str(value)] = group.reset_index(drop=True)
    return groups


def export_split(df, column, output_dir, base_name="拆分结果", formatter=None):
    """按字段值拆分并导出为独立 Excel 文件，每个文件的工作表以字段值命名。

    formatter 为可选的可调用对象，接收 DataFrame 并返回处理后的 DataFrame。
    返回列表，每项为 {"file": 文件路径, "sheet": 工作表名, "rows": 行数}。
    """
    groups = split_by_column(df, column)
    if not groups:
        raise ValueError("该字段没有可用于拆分的非空取值。")
    os.makedirs(output_dir, exist_ok=True)

    keys = list(groups.keys())
    sheet_names = _unique_names([sanitize_sheet_name(k) for k in keys], MAX_SHEET_NAME_LENGTH)
    file_stems = _unique_names(
        [_INVALID_FILE_CHARS.sub("_", k)[:80] or "空值" for k in keys], 80
    )

    results = []
    for key, sheet, stem in zip(keys, sheet_names, file_stems):
        sub = groups[key]
        if formatter is not None:
            sub = formatter(sub)
        path = os.path.join(output_dir, f"{base_name}_{stem}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            sub.to_excel(writer, sheet_name=sheet, index=False)
        results.append({"file": path, "sheet": sheet, "rows": len(sub)})
    return results
