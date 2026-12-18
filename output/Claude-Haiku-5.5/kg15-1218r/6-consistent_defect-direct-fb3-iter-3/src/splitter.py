"""Data splitting by categorical field and export to Excel / CSV."""
import codecs
import os
import re

import pandas as pd

INVALID_SHEET_CHARS = set("[]:*?/\\")
MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}


def check_sheet_name(name):
    """Return a list of Chinese problem descriptions for a worksheet name (empty if legal)."""
    text = str(name)
    problems = []
    if text.strip() == "":
        problems.append("名称为空")
    bad = sorted({c for c in text if c in INVALID_SHEET_CHARS})
    if bad:
        problems.append("包含非法字符：" + " ".join(bad))
    if len(text) > MAX_SHEET_NAME_LENGTH:
        problems.append(f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符")
    if text.strip().lower() in RESERVED_SHEET_NAMES:
        problems.append("为 Excel 保留名称")
    if text.startswith("'") or text.endswith("'"):
        problems.append("不能以单引号开头或结尾")
    return problems


def make_sheet_name(value, used):
    """Convert a field value into a legal, unique worksheet name.

    `used` is a set of names already taken; the new name is added to it.
    """
    text = "".join("_" if c in INVALID_SHEET_CHARS else c for c in str(value))
    text = text.strip().strip("'")
    if not text:
        text = "Sheet"
    if text.lower() in RESERVED_SHEET_NAMES:
        text += "_"
    base = text[:MAX_SHEET_NAME_LENGTH]
    name = base
    idx = 1
    taken = {u.lower() for u in used}
    while name.lower() in taken:
        suffix = f"_{idx}"
        name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        idx += 1
    used.add(name)
    return name


def validate_encoding(encoding):
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")


def split_by_field(df, field):
    """Split data by the values of a categorical field. Missing values are skipped."""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    valid = df[df[field].notna()]
    groups = {}
    for value, sub in valid.groupby(field, sort=False):
        groups[str(value)] = sub.reset_index(drop=True)
    if not groups:
        raise ValueError("该字段没有有效的分组值。")
    return groups


def export_split_excel(groups, path, formatter=None):
    """Export each group as an independent worksheet of one Excel file.

    Returns a mapping {group_value: worksheet_name}.
    """
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    used = set()
    mapping = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for key, sub in groups.items():
            name = make_sheet_name(key, used)
            mapping[key] = name
            data = formatter(sub) if formatter else sub
            data.to_excel(writer, sheet_name=name, index=False)
    return mapping


def export_split_csv(groups, directory, delimiter=",", encoding="utf-8-sig", formatter=None):
    """Export each group to its own CSV file. Returns the list of written paths."""
    if not groups:
        raise ValueError("没有可导出的分组数据。")
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    validate_encoding(encoding)
    os.makedirs(directory, exist_ok=True)
    written = []
    used_names = set()
    for key, sub in groups.items():
        base = re.sub(r'[\\/:*?"<>|]', "_", str(key)).strip() or "group"
        name = base
        idx = 1
        while name.lower() in used_names:
            name = f"{base}_{idx}"
            idx += 1
        used_names.add(name.lower())
        path = os.path.join(directory, f"{name}.csv")
        data = formatter(sub) if formatter else sub
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        written.append(path)
    return written
