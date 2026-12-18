"""数据拆分与导出模块：按字段拆分、Excel 工作表命名校验、CSV 批量导出。"""
import codecs
import os
import re

import pandas as pd

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')


def _ensure_parent_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _check_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError("不支持的编码格式。")


def _label(value):
    if pd.isna(value):
        return "空值"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def split_by_column(df, column):
    """按字段取值拆分数据，返回 {取值标签: DataFrame}。"""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    groups = {}
    for value, group in df.groupby(column, sort=False, dropna=False):
        label = _label(value)
        if label in groups:
            groups[label] = pd.concat([groups[label], group], ignore_index=True)
        else:
            groups[label] = group.reset_index(drop=True)
    return groups


def sanitize_sheet_name(name, used):
    """将取值转换为合法的 Excel 工作表名（去除非法字符、限长、避免重名）。

    used 为已使用名称的小写集合，函数会将新名称加入其中。
    """
    base = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    base = (base or "Sheet")[:MAX_SHEET_NAME_LENGTH]
    candidate, index = base, 1
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate.lower())
    return candidate


def apply_export_formatting(df, decimals=None):
    """应用导出格式化规则：对浮点字段统一保留指定小数位。decimals 为 None 时不处理。"""
    if decimals is None:
        return df
    result = df.copy()
    for col in result.columns:
        if pd.api.types.is_float_dtype(result[col]):
            result[col] = result[col].round(decimals)
    return result


def export_excel(df, path, decimals=None):
    """将单个 DataFrame 导出为 Excel 文件。"""
    _ensure_parent_dir(path)
    apply_export_formatting(df, decimals).to_excel(path, index=False, engine="openpyxl")
    return path


def export_split_excel(groups, path, decimals=None):
    """将拆分后的数据分别写入同一 Excel 文件的不同工作表。

    返回 {原始取值标签: 实际工作表名}，便于提示名称是否经过修正。
    """
    if not groups:
        raise ValueError("没有可导出的数据。")
    _ensure_parent_dir(path)
    used = set()
    name_map = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for label, group in groups.items():
            sheet = sanitize_sheet_name(label, used)
            name_map[label] = sheet
            apply_export_formatting(group, decimals).to_excel(writer, sheet_name=sheet, index=False)
    return name_map


def export_csv(df, path, delimiter=",", encoding="utf-8-sig", decimals=None):
    """导出单个 CSV 文件，需指定分隔符与编码。"""
    _check_encoding(encoding)
    _ensure_parent_dir(path)
    apply_export_formatting(df, decimals).to_csv(
        path, sep=delimiter, index=False, encoding=encoding
    )
    return path


def export_split_csv(groups, directory, delimiter=",", encoding="utf-8-sig", decimals=None):
    """批量导出拆分后的数据为多个 CSV 文件，返回文件路径列表。"""
    _check_encoding(encoding)
    if not groups:
        raise ValueError("没有可导出的数据。")
    os.makedirs(directory, exist_ok=True)
    used = set()
    files = []
    for label, group in groups.items():
        base = INVALID_FILE_CHARS.sub("_", str(label)).strip() or "data"
        name, index = base, 1
        while name.lower() in used:
            name = f"{base}_{index}"
            index += 1
        used.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        export_csv(group, path, delimiter, encoding, decimals)
        files.append(path)
    return files
