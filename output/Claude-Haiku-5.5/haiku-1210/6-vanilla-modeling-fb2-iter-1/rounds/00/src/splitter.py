"""按分类字段拆分数据，并导出为独立 Excel 文件或批量 CSV 文件。"""

import codecs
import os
import re

import pandas as pd

from data_io import sanitize_sheet_name, write_excel

INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
EMPTY_KEY_LABEL = "空值"


def _key_text(value):
    return EMPTY_KEY_LABEL if pd.isna(value) else str(value)


def split_by_field(df, field):
    """按分类字段的取值拆分数据，返回 {取值: DataFrame}。"""
    if field not in df.columns:
        raise ValueError("字段“%s”不存在" % field)
    keys = df[field].map(_key_text)
    parts = {}
    for key in keys.unique():
        parts[key] = df[keys == key].reset_index(drop=True)
    return parts


def _safe_filename(text):
    cleaned = INVALID_FILENAME_CHARS.sub("_", str(text)).strip().strip(".")
    return cleaned[:100] or "未命名"


def _unique_name(base, used):
    name = base
    index = 1
    while name.lower() in used:
        index += 1
        name = "%s_%d" % (base, index)
    used.add(name.lower())
    return name


def export_split_excel(parts, output_dir, base_name, formatter=None):
    """每个类别导出为一个独立 Excel 文件，工作表名使用合法的类别值。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used = set()
    for key, part in parts.items():
        sheet = sanitize_sheet_name(key)
        filename = _unique_name(_safe_filename("%s_%s" % (base_name, key)), used)
        data = formatter(part) if formatter else part
        path = os.path.join(output_dir, filename + ".xlsx")
        write_excel(path, {sheet: data})
        paths.append(path)
    return paths


def export_split_csv(parts, output_dir, base_name, delimiter=",",
                     encoding="utf-8-sig", formatter=None):
    """每个类别批量导出为 CSV 文件，需指定分隔符与编码。"""
    if not delimiter or len(delimiter) != 1:
        raise ValueError("CSV 分隔符必须为单个字符")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError("不支持的文件编码：%s" % encoding)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used = set()
    for key, part in parts.items():
        filename = _unique_name(_safe_filename("%s_%s" % (base_name, key)), used)
        data = formatter(part) if formatter else part
        path = os.path.join(output_dir, filename + ".csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths
