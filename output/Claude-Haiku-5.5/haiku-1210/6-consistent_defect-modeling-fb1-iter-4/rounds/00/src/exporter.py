"""数据拆分与导出模块：按字段拆分、合法工作表名检查、Excel与CSV导出。"""

import codecs
import os
import re

import pandas as pd

from data_processor import apply_formatting_rule

SHEET_NAME_MAX_LENGTH = 31
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|]')
NULL_GROUP_NAME = "空值"


def sanitize_filename(name):
    """将任意文本转换为合法的文件名片段。"""
    cleaned = _ILLEGAL_FILE_CHARS.sub("_", str(name)).strip().strip(".")
    return (cleaned or "export")[:100]


def legal_sheet_name(value, used=None):
    """将字段值转换为合法的Excel工作表名（去除非法字符、限制31字符、保证唯一）。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not text:
        text = NULL_GROUP_NAME
    text = text[:SHEET_NAME_MAX_LENGTH]
    if used is None:
        used = set()
    candidate = text
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = text[:SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def build_sheet_name_map(values):
    """为一组取值生成合法且唯一的工作表名映射 {取值: 工作表名}。"""
    used = set()
    return {value: legal_sheet_name(value, used) for value in values}


def validate_encoding(encoding):
    """校验编码名称是否受支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def split_by_field(df, field_name):
    """按字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    groups = {}
    for value, subset in df.groupby(field_name, dropna=False, sort=False):
        key = NULL_GROUP_NAME if pd.isna(value) else str(value)
        if key in groups:
            groups[key] = pd.concat([groups[key], subset])
        else:
            groups[key] = subset
    return {key: frame.reset_index(drop=True) for key, frame in groups.items()}


def export_split_excel(groups, out_dir, base_name, rule=None):
    """将每个拆分组导出为独立的Excel文件，工作表名使用合法的取值名称。返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    sheet_map = build_sheet_name_map(groups.keys())
    paths = []
    for index, (key, subset) in enumerate(groups.items(), 1):
        data = apply_formatting_rule(subset, rule) if rule is not None else subset
        file_name = f"{sanitize_filename(base_name)}_{index}_{sanitize_filename(key)}.xlsx"
        path = os.path.join(out_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_map[key], index=False)
        paths.append(path)
    return paths


def export_csv_batch(groups, out_dir, base_name, delimiter=",", encoding="utf-8-sig", rule=None):
    """批量导出为CSV文件，需指定分隔符与编码。返回文件路径列表。"""
    validate_encoding(encoding)
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, (key, subset) in enumerate(groups.items(), 1):
        data = apply_formatting_rule(subset, rule) if rule is not None else subset
        file_name = f"{sanitize_filename(base_name)}_{index}_{sanitize_filename(key)}.csv"
        path = os.path.join(out_dir, file_name)
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def save_dataframe(df, path):
    """按扩展名保存为 .xlsx 或 .csv 文件。"""
    ext = os.path.splitext(path)[1].lower()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    elif ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        raise ValueError("仅支持保存为 .xlsx 或 .csv 格式")
    return path


def load_dataframe(path):
    """按扩展名读取 .xlsx 或 .csv 结果文件。"""
    if not os.path.isfile(path):
        raise ValueError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return pd.read_excel(path, engine="openpyxl")
    if ext == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    raise ValueError("仅支持读取 .xlsx 或 .csv 格式的文件")
