"""数据拆分与导出模块：按字段拆分、Excel/CSV 导出。"""

import os

import pandas as pd

from src.data_processor import apply_format_config, to_text
from src.utils import check_sheet_name, safe_filename, sanitize_sheet_name

ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
NULL_KEY = "空值"


def split_by_field(df, field):
    """按分类字段取值拆分数据。

    返回 (groups, notices)：
      groups 为 {合法工作表名: 子DataFrame}；
      notices 为名称调整提示列表。
    """
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    keys = df[field].map(lambda v: NULL_KEY if pd.isna(v) else to_text(v))
    groups = {}
    notices = []
    used = []
    for raw_key in keys.unique():
        subset = df[keys == raw_key].copy()
        ok, reason = check_sheet_name(raw_key)
        duplicate = raw_key.lower() in [u.lower() for u in used]
        if ok and not duplicate:
            name = raw_key
        else:
            name = sanitize_sheet_name(raw_key, used)
            cause = reason if not ok else "名称与其他分组重复"
            notices.append(f"取值 '{raw_key}' 不能直接作为工作表名（{cause}），已改为 '{name}'。")
        used.append(name)
        groups[name] = subset
    return groups, notices


def export_split_excel(groups, output_dir, format_config=None):
    """每个分组输出为独立的 Excel 文件，工作表名称即分组名称。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    written = []
    for name, subset in groups.items():
        data = apply_format_config(subset, format_config)
        path = os.path.join(output_dir, f"{safe_filename(name)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=name, index=False)
        written.append(path)
    return written


def export_excel(df, path, sheet_name="Sheet1", format_config=None):
    """将数据导出为单个 Excel 文件。"""
    ok, reason = check_sheet_name(sheet_name)
    if not ok:
        raise ValueError(f"工作表名称无效：{reason}")
    if not path.lower().endswith(".xlsx"):
        path = path + ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data = apply_format_config(df, format_config)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet_name, index=False)
    return path


def _validate_csv_options(delimiter, encoding):
    if not delimiter:
        raise ValueError("分隔符不能为空。")
    if encoding not in ENCODINGS:
        raise ValueError("编码无效，请选择 utf-8-sig、utf-8 或 gbk。")


def export_csv(df, path, delimiter=",", encoding="utf-8-sig", format_config=None):
    """将数据导出为单个 CSV 文件。"""
    _validate_csv_options(delimiter, encoding)
    if not path.lower().endswith(".csv"):
        path = path + ".csv"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    data = apply_format_config(df, format_config)
    data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
    return path


def export_split_csv(groups, output_dir, delimiter=",", encoding="utf-8-sig",
                     format_config=None):
    """批量导出：每个分组输出一个 CSV 文件。返回文件路径列表。"""
    _validate_csv_options(delimiter, encoding)
    os.makedirs(output_dir, exist_ok=True)
    written = []
    for name, subset in groups.items():
        data = apply_format_config(subset, format_config)
        path = os.path.join(output_dir, f"{safe_filename(name)}.csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        written.append(path)
    return written
