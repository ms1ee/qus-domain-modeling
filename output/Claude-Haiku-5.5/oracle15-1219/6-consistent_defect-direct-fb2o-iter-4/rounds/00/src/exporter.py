"""数据拆分与导出：按字段拆分、Excel 与 CSV 导出。"""
import codecs
import os
import re

import pandas as pd

from data_processor import apply_format_rules

MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}
_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|]')


def check_sheet_name(name):
    """检查字段值是否可作为 Excel 工作表名称。返回 (是否合法, 不合法原因)。"""
    text = str(name)
    if not text.strip():
        return False, "字段值为空"
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False, f"长度超过 {MAX_SHEET_NAME_LENGTH} 个字符"
    if _INVALID_SHEET_CHARS.search(text):
        return False, "包含非法字符 \\ / * ? : [ ]"
    if text.startswith("'") or text.endswith("'"):
        return False, "不能以单引号开头或结尾"
    if text.lower() in RESERVED_SHEET_NAMES:
        return False, "与 Excel 保留名称冲突"
    return True, ""


def _legal_sheet_name(value):
    """返回可用作工作表名称的文本；不合法时自动修正。"""
    ok, _ = check_sheet_name(value)
    if ok:
        return str(value)
    text = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    if text.lower() in RESERVED_SHEET_NAMES:
        text = text + "_"
    return text[:MAX_SHEET_NAME_LENGTH]


def sheet_name_notices(groups):
    """返回需要自动修正工作表名称的提示信息列表（中文）。"""
    notices = []
    for value in groups:
        ok, reason = check_sheet_name(value)
        if not ok:
            notices.append(
                f"字段值 “{value}” 不能直接作为工作表名称（{reason}），"
                f"已修正为 “{_legal_sheet_name(value)}”。"
            )
    return notices


def _safe_file_stem(value):
    text = _INVALID_FILE_CHARS.sub("_", str(value)).strip()
    return text[:100] or "unnamed"


def _unique_path(directory, file_name):
    stem, ext = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    counter = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{counter}{ext}")
        counter += 1
    return path


def validate_encoding(encoding):
    """校验编码名称是否受支持。"""
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def split_by_field(df, column):
    """按字段值拆分数据，返回 {字段值文本: DataFrame}。空值记录不参与拆分。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    groups = {}
    for value, part in df.groupby(column, sort=False, dropna=True):
        groups[str(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("没有可拆分的数据。")
    return groups


def export_split_excel(groups, output_dir, rules=None):
    """每个拆分结果输出为一个独立 Excel 文件，工作表名称使用合法的字段值。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for value, part in groups.items():
        data = apply_format_rules(part, rules)
        path = _unique_path(output_dir, _safe_file_stem(value) + ".xlsx")
        sheet = _legal_sheet_name(value)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths


def export_split_csv(groups, output_dir, delimiter=",", encoding="utf-8-sig", rules=None):
    """批量导出为 CSV 文件，每个拆分结果一个文件。返回文件路径列表。"""
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for value, part in groups.items():
        data = apply_format_rules(part, rules)
        path = _unique_path(output_dir, _safe_file_stem(value) + ".csv")
        data.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        paths.append(path)
    return paths


def export_dataframe(df, path, file_format, delimiter=",", encoding="utf-8-sig", rules=None):
    """导出单个 DataFrame。file_format: "excel" 或 "csv"。返回文件路径。"""
    if file_format not in ("excel", "csv"):
        raise ValueError("导出格式必须为 excel 或 csv。")
    data = apply_format_rules(df, rules)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if file_format == "excel":
        data.to_excel(path, index=False, sheet_name="Sheet1", engine="openpyxl")
    else:
        validate_encoding(encoding)
        data.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path
