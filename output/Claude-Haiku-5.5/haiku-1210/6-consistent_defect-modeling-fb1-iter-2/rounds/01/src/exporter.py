"""数据拆分与导出：工作表名称合法性校验、按字段拆分、Excel/CSV 批量导出。"""

from __future__ import annotations

import codecs
import os
import re

import pandas as pd

from data_processor import FormattingRule, apply_formatting_rule

MAX_SHEET_NAME_LENGTH = 31
RESERVED_SHEET_NAMES = {"history"}
_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/?*\[\]:]")
_ILLEGAL_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def check_sheet_name(value) -> list[str]:
    """检查取值是否可直接作为 Excel 工作表名，返回不合法原因列表（空列表表示合法）。"""
    text = str(value)
    problems: list[str] = []
    if not text.strip():
        problems.append("名称为空")
    if len(text) > MAX_SHEET_NAME_LENGTH:
        problems.append("长度超过31个字符")
    if _ILLEGAL_SHEET_CHARS.search(text):
        problems.append("包含非法字符 \\ / ? * [ ] :")
    if text.startswith("'") or text.endswith("'"):
        problems.append("不能以单引号开头或结尾")
    if text.strip().lower() in RESERVED_SHEET_NAMES:
        problems.append("与保留名称 History 冲突")
    return problems


def make_sheet_name(value, used: set[str]) -> str:
    """将取值转换为合法且唯一的工作表名称。"""
    text = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'").strip()
    if not text:
        text = "Sheet"
    if text.lower() in RESERVED_SHEET_NAMES:
        text = f"{text}_"
    text = text[:MAX_SHEET_NAME_LENGTH]
    candidate = text
    index = 1
    taken = {name.lower() for name in used}
    while candidate.lower() in taken:
        suffix = f"_{index}"
        candidate = text[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def split_by_field(df: pd.DataFrame, field_name: str) -> tuple[dict[str, pd.DataFrame], int]:
    """按字段取值拆分数据集，返回 ({取值: 子数据集}, 被跳过的缺失值记录数)。"""
    if field_name not in df.columns:
        raise ValueError(f"字段不存在：{field_name}")
    valid = df[df[field_name].notna()]
    groups: dict[str, pd.DataFrame] = {}
    for value, subset in valid.groupby(field_name, sort=False):
        groups[str(value)] = subset.reset_index(drop=True)
    return groups, int(df[field_name].isna().sum())


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def _safe_filename(text: str) -> str:
    cleaned = _ILLEGAL_FILENAME_CHARS.sub("_", str(text)).strip("._")
    return cleaned[:80] or "group"


def _unique_path(directory: str, file_name: str) -> str:
    stem, extension = os.path.splitext(file_name)
    path = os.path.join(directory, file_name)
    index = 1
    while os.path.exists(path):
        path = os.path.join(directory, f"{stem}_{index}{extension}")
        index += 1
    return path


def _maybe_format(frame: pd.DataFrame, rule: FormattingRule | None, apply_formatting: bool) -> pd.DataFrame:
    if apply_formatting and rule is not None:
        return apply_formatting_rule(frame, rule)
    return frame


def export_split_excel(groups: dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       rule: FormattingRule | None = None,
                       apply_formatting: bool = False) -> list[tuple[str, str, str]]:
    """每个拆分取值输出一个独立 Excel 文件，工作表名称即合法化后的取值。

    返回 [(原始取值, 工作表名称, 文件路径), ...]。
    """
    os.makedirs(output_dir, exist_ok=True)
    results: list[tuple[str, str, str]] = []
    prefix = _safe_filename(base_name)
    for group, frame in groups.items():
        data = _maybe_format(frame, rule, apply_formatting)
        sheet_name = make_sheet_name(group, set())
        path = _unique_path(output_dir, f"{prefix}_{_safe_filename(group)}.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet_name, index=False)
        results.append((group, sheet_name, path))
    return results


def export_split_csv(groups: dict[str, pd.DataFrame], output_dir: str, base_name: str,
                     delimiter: str, encoding: str,
                     rule: FormattingRule | None = None,
                     apply_formatting: bool = False) -> list[str]:
    """批量导出 CSV，每个拆分取值一个文件。返回文件路径列表。"""
    validate_encoding(encoding)
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    os.makedirs(output_dir, exist_ok=True)
    paths: list[str] = []
    prefix = _safe_filename(base_name)
    for group, frame in groups.items():
        data = _maybe_format(frame, rule, apply_formatting)
        path = _unique_path(output_dir, f"{prefix}_{_safe_filename(group)}.csv")
        data.to_csv(path, sep=delimiter, index=False, encoding=encoding)
        paths.append(path)
    return paths


def export_dataframe_excel(df: pd.DataFrame, file_path: str, sheet_name: str = "Sheet1",
                           rule: FormattingRule | None = None,
                           apply_formatting: bool = False) -> str:
    """将整张数据表导出为 Excel 文件。"""
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    data = _maybe_format(df, rule, apply_formatting)
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name=sheet_name, index=False)
    return file_path
