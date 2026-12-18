"""数据拆分与导出：Excel 多工作表、CSV 批量导出。"""

import os
import re

import pandas as pd

from data_processor.formatting import apply_format_rules

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
MAX_SHEET_NAME_LENGTH = 31


def safe_filename(name):
    """将任意文本转换为合法文件名。"""
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(name)).strip()
    return cleaned[:100] or "未命名"


def sanitize_sheet_name(name, used):
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限长、去重）。

    used 为已使用名称的集合（统一小写保存），函数会将结果加入该集合。
    """
    cleaned = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not cleaned:
        cleaned = "Sheet"
    cleaned = cleaned[:MAX_SHEET_NAME_LENGTH]
    base = cleaned
    index = 1
    while cleaned.lower() in used:
        suffix = f"_{index}"
        cleaned = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(cleaned.lower())
    return cleaned


def split_by_field(df, column):
    """按分类字段的取值拆分数据，返回 {取值文本: DataFrame}。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    groups = {}
    for key, part in df.groupby(column, dropna=False, sort=False):
        label = "空值" if pd.isna(key) else str(key)
        if label in groups:
            groups[label] = pd.concat([groups[label], part])
        else:
            groups[label] = part
    return {k: v.reset_index(drop=True) for k, v in groups.items()}


def _ensure_parent_dir(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def export_excel(df, path, sheet_name="Sheet1", rules=None):
    """导出单个 DataFrame 为 Excel 文件，可选应用格式规则。"""
    data = apply_format_rules(df, rules) if rules else df
    _ensure_parent_dir(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def export_split_excel(groups, path, rules=None):
    """将多个分组分别写入同一 Excel 文件的不同工作表。

    返回列表 [(原始取值, 实际工作表名)]。
    """
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    _ensure_parent_dir(path)
    used = set()
    mapping = []
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, data in groups.items():
            sheet = sanitize_sheet_name(key, used)
            output = apply_format_rules(data, rules) if rules else data
            output.to_excel(writer, sheet_name=sheet, index=False)
            mapping.append((key, sheet))
    return mapping


def export_csv_batch(groups, directory, delimiter=",", encoding="utf-8-sig", rules=None):
    """将多个分组分别导出为 CSV 文件，返回生成的文件路径列表。"""
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    try:
        "test".encode(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    os.makedirs(directory, exist_ok=True)
    used = set()
    paths = []
    for key, data in groups.items():
        base = safe_filename(key)
        name = base
        index = 1
        while name.lower() in used:
            name = f"{base}_{index}"
            index += 1
        used.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        output = apply_format_rules(data, rules) if rules else data
        output.to_csv(path, index=False, sep=delimiter, encoding=encoding)
        paths.append(path)
    return paths
