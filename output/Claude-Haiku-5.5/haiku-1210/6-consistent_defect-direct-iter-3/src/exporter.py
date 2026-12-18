"""数据拆分与导出模块：按分类字段拆分、Excel 工作表命名校验、Excel/CSV 导出。"""
import codecs
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|]+')
MAX_SHEET_NAME_LENGTH = 31
NULL_GROUP_NAME = "空值"


def _to_text(value):
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def ensure_extension(path, ext):
    """补全文件扩展名并返回绝对路径。"""
    path = str(path).strip().strip('"').strip("'")
    if not path:
        raise ValueError("文件路径不能为空。")
    if not path.lower().endswith(ext):
        path += ext
    return os.path.abspath(path)


def validate_encoding(name):
    """校验编码名称是否受支持。"""
    try:
        codecs.lookup(name)
    except LookupError:
        raise ValueError(f"不支持的编码：{name}")
    return name


def _ensure_parent_dir(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _unique_names(keys, cleaner, max_len):
    """将原始取值转换为合法且唯一的名称，返回 {原始取值: 名称}。"""
    names = {}
    used = set()
    for key in keys:
        base = cleaner(key)[:max_len] or "Sheet"
        name = base
        idx = 1
        while name.lower() in used:
            suffix = f"_{idx}"
            name = base[:max_len - len(suffix)] + suffix
            idx += 1
        used.add(name.lower())
        names[key] = name
    return names


def _clean_sheet(raw):
    text = INVALID_SHEET_CHARS.sub("_", str(raw)).strip().strip("'")
    return text


def build_sheet_names(keys):
    """为拆分取值生成合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    return _unique_names(list(keys), _clean_sheet, MAX_SHEET_NAME_LENGTH)


def build_file_names(keys):
    """为拆分取值生成合法的文件名。"""
    return _unique_names(list(keys), lambda s: INVALID_FILE_CHARS.sub("_", str(s)).strip(), 100)


def split_by_column(df, column):
    """按分类字段取值拆分数据集，返回 {取值字符串: DataFrame}；缺失值归入“空值”组。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    keys = df[column].map(lambda v: NULL_GROUP_NAME if _to_text(v) == "" else _to_text(v))
    groups = {}
    for key in keys.unique():
        groups[key] = df[keys == key].copy()
    return groups


def export_excel(df, path, formatter=None):
    """导出单个 Excel 文件（工作表名为“数据”）。"""
    out = formatter(df) if formatter else df
    _ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, sheet_name="数据", index=False)
    return path


def export_split_excel(groups, path, formatter=None):
    """将拆分结果导出为同一个 Excel 文件的多个工作表，返回 {原始取值: 工作表名}。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    names = build_sheet_names(groups.keys())
    _ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            out = formatter(sub) if formatter else sub
            out.to_excel(writer, sheet_name=names[key], index=False)
    return names


def export_csv(df, path, delimiter, encoding, formatter=None):
    """导出单个 CSV 文件。"""
    out = formatter(df) if formatter else df
    _ensure_parent_dir(path)
    out.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path


def export_split_csv(groups, directory, delimiter, encoding, formatter=None):
    """将拆分结果批量导出为多个 CSV 文件，返回文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据分组。")
    os.makedirs(directory, exist_ok=True)
    names = build_file_names(groups.keys())
    paths = []
    for key, sub in groups.items():
        out = formatter(sub) if formatter else sub
        path = os.path.join(directory, f"{names[key]}.csv")
        out.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths
