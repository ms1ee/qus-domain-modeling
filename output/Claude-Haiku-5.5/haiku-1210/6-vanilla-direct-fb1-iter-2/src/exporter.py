"""数据拆分与导出模块：按字段拆分、Excel/CSV 导出及格式规则应用。"""

import codecs
import os
import re

import pandas as pd

from data_processor import apply_format_rules

INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def legal_sheet_name(value, existing=()):
    """
    将字段值转换为合法的 Excel 工作表名称。
    返回 (名称, 是否进行了调整)。
    """
    original = str(value)
    name = INVALID_SHEET_CHARS.sub("_", original).strip().strip("'")
    changed = name != original
    if not name:
        name = "Sheet"
        changed = True
    name = name[:MAX_SHEET_NAME_LENGTH]

    taken = {str(item).lower() for item in existing}
    if name.lower() in taken:
        base = name
        index = 1
        while True:
            suffix = f"_{index}"
            candidate = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
            if candidate.lower() not in taken:
                break
            index += 1
        name = candidate
        changed = True
    return name, changed


def split_by_column(df, column):
    """
    按分类字段的取值拆分数据。
    返回 (groups, renamed)：groups 为 {工作表名: DataFrame}，
    renamed 为 [(原始值, 调整后名称), ...]。
    """
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    groups = {}
    renamed = []
    for value, subset in df.groupby(column, sort=False, dropna=False):
        label = "空值" if pd.isna(value) else str(value)
        name, changed = legal_sheet_name(label, existing=groups.keys())
        if changed:
            renamed.append((label, name))
        groups[name] = subset.reset_index(drop=True)
    return groups, renamed


def make_formatter(rules):
    """根据格式规则生成导出时使用的格式化函数。"""
    def formatter(frame):
        return apply_format_rules(frame, rules)
    return formatter


def export_split_excel(groups, path, formatter=None):
    """将多个 DataFrame 分别写入同一 Excel 文件的不同工作表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in groups.items():
            data = formatter(frame) if formatter else frame
            data.to_excel(writer, sheet_name=name, index=False)
    return path


def validate_encoding(encoding):
    """校验编码名称是否受支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc


def export_csv(df, path, delimiter=",", encoding="utf-8-sig"):
    """导出单个 CSV 文件。"""
    validate_encoding(encoding)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    df.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_split_csv(groups, directory, delimiter=",", encoding="utf-8-sig"):
    """批量导出多个 CSV 文件到目录，文件名为分组名称。返回路径列表。"""
    if not groups:
        raise ValueError("没有可导出的数据。")
    validate_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    paths = []
    for name, frame in groups.items():
        safe_name = INVALID_FILENAME_CHARS.sub("_", str(name))
        path = os.path.join(directory, f"{safe_name}.csv")
        paths.append(export_csv(frame, path, delimiter, encoding))
    return paths
