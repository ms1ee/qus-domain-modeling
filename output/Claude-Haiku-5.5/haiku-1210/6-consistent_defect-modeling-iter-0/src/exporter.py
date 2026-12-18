"""数据拆分与导出：分类拆分、合法工作表名校验、Excel 与 CSV 导出。"""

import codecs
import os
import re
from dataclasses import dataclass

import pandas as pd

from src.data_processor import FormattingRule, apply_formatting_rules

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
EMPTY_GROUP_NAME = "空值"


class ExportError(ValueError):
    """拆分或导出失败。"""


@dataclass
class SplitRule:
    field_name: str
    legal_sheet_name_check: bool = True


@dataclass
class OutputFileInfo:
    fileName: str
    filePath: str
    fileType: str


def is_legal_sheet_name(name):
    """检查工作表名是否合法，返回 (是否合法, 原因)。"""
    text = str(name)
    if not text.strip():
        return False, "名称不能为空"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    if INVALID_SHEET_CHARS.search(text):
        return False, "包含非法字符 : \\ / ? * [ ]"
    if text.startswith("'") or text.endswith("'"):
        return False, "不能以单引号开头或结尾"
    return True, ""


def make_legal_sheet_name(value, used_names):
    """将字段取值转换为合法工作表名，并保证唯一（大小写不敏感）。"""
    text = EMPTY_GROUP_NAME if pd.isna(value) else str(value)
    text = INVALID_SHEET_CHARS.sub("_", text).strip().strip("'")
    if not text:
        text = "工作表"
    text = text[:MAX_SHEET_NAME_LENGTH]
    base = text
    index = 1
    while text.lower() in used_names:
        suffix = f"_{index}"
        text = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used_names.add(text.lower())
    return text


def safe_filename(name):
    """将名称转换为安全的文件名。"""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_")
    return cleaned or "未命名"


def split_by_field(df, rule):
    """按分类字段取值拆分数据。

    返回 (parts, name_map)：parts 为 {工作表名: DataFrame}，
    name_map 为 {原始取值: 工作表名}。
    """
    if rule.field_name not in df.columns:
        raise ExportError(f"拆分字段 '{rule.field_name}' 不存在。")
    parts = {}
    name_map = {}
    used = set()
    for value, subset in df.groupby(rule.field_name, sort=False, dropna=False):
        if rule.legal_sheet_name_check:
            name = make_legal_sheet_name(value, used)
        else:
            name = EMPTY_GROUP_NAME if pd.isna(value) else str(value)
            if name in parts:
                raise ExportError(f"取值 '{name}' 重复，无法作为工作表名。")
        parts[name] = subset.reset_index(drop=True)
        name_map[str(value)] = name
    if not parts:
        raise ExportError("拆分结果为空。")
    return parts, name_map


def export_frames_to_excel(frames, file_path, rule=None, apply_rules=False):
    """将若干 DataFrame 写入同一个 Excel 文件，每个 DataFrame 对应一个工作表。"""
    if not frames:
        raise ExportError("没有可导出的数据。")
    for name in frames:
        legal, reason = is_legal_sheet_name(name)
        if not legal:
            raise ExportError(f"工作表名 '{name}' 不合法：{reason}")
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        for name, frame in frames.items():
            output = frame
            if apply_rules and rule is not None:
                output = apply_formatting_rules(frame, rule)
            output.to_excel(writer, sheet_name=name, index=False)
    return OutputFileInfo(
        fileName=os.path.basename(file_path),
        filePath=os.path.abspath(file_path),
        fileType="xlsx",
    )


def export_frames_to_csv(frames, output_dir, base_name, delimiter, encoding,
                         rule=None, apply_rules=False):
    """批量导出为 CSV，每个 DataFrame 生成一个文件。"""
    if not frames:
        raise ExportError("没有可导出的数据。")
    if delimiter == "":
        raise ExportError("分隔符不能为空。")
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ExportError(f"不支持的编码：{encoding}")
    os.makedirs(output_dir, exist_ok=True)
    outputs = []
    for name, frame in frames.items():
        output = frame
        if apply_rules and rule is not None:
            output = apply_formatting_rules(frame, rule)
        file_name = f"{safe_filename(base_name)}_{safe_filename(name)}.csv"
        path = os.path.abspath(os.path.join(output_dir, file_name))
        output.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        outputs.append(OutputFileInfo(file_name, path, "csv"))
    return outputs
