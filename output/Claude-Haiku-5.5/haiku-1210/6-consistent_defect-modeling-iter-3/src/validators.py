"""命令行输入校验模块。所有校验错误提示均为中文。"""

from __future__ import annotations

import codecs
import math
import os
from typing import Callable, List, Optional, Sequence, Tuple, TypeVar

T = TypeVar("T")


class ValidationError(Exception):
    """用户输入校验失败时抛出，携带原始输入与中文提示信息。"""

    def __init__(self, input_value: str, message_cn: str) -> None:
        super().__init__(message_cn)
        self.input_value = input_value
        self.message_cn = message_cn


def read_input(prompt: str) -> str:
    """读取一行用户输入并去除首尾空白。"""
    return input(prompt).strip()


def print_error(error: ValidationError) -> None:
    """以中文打印输入错误提示。"""
    print(f"输入错误：{error.message_cn}")


def ask_with_parser(prompt: str, parser: Callable[[str], T]) -> T:
    """反复提示用户输入，直到解析器通过为止。"""
    while True:
        raw = read_input(prompt)
        try:
            return parser(raw)
        except ValidationError as err:
            print_error(err)


def parse_int(raw: str, default: Optional[int] = None,
              min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    if raw == "":
        if default is not None:
            return default
        raise ValidationError(raw, "输入不能为空，请输入整数。")
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(raw, "请输入有效的整数。") from None
    if min_value is not None and value < min_value:
        raise ValidationError(raw, f"输入值不能小于 {min_value}。")
    if max_value is not None and value > max_value:
        raise ValidationError(raw, f"输入值不能大于 {max_value}。")
    return value


def parse_float(raw: str, default: Optional[float] = None, positive: bool = False) -> float:
    if raw == "":
        if default is not None:
            return default
        raise ValidationError(raw, "输入不能为空，请输入数值。")
    try:
        value = float(raw)
    except ValueError:
        raise ValidationError(raw, "请输入有效的数值。") from None
    if math.isnan(value) or math.isinf(value):
        raise ValidationError(raw, "数值必须为有限数。")
    if positive and value <= 0:
        raise ValidationError(raw, "数值必须大于 0。")
    return value


def parse_choice(raw: str, options: Sequence[Tuple[str, str]]) -> str:
    """根据编号、取值或显示名称解析选项，返回选项的取值。"""
    if raw.isdigit():
        index = int(raw)
        if 1 <= index <= len(options):
            return options[index - 1][0]
    for value, label in options:
        if raw.lower() == value.lower() or raw == label:
            return value
    raise ValidationError(raw, f"请输入有效的选项编号（1-{len(options)}）。")


def parse_yes_no(raw: str, default: bool = False) -> bool:
    if raw == "":
        return default
    lowered = raw.lower()
    if lowered in ("y", "yes", "是", "1"):
        return True
    if lowered in ("n", "no", "否", "0"):
        return False
    raise ValidationError(raw, "请输入 y（是）或 n（否）。")


def parse_text(raw: str, allow_empty: bool = False) -> str:
    if raw == "" and not allow_empty:
        raise ValidationError(raw, "输入不能为空。")
    return raw


def parse_columns(raw: str, columns: List[str], allow_empty: bool = False) -> List[str]:
    """解析逗号分隔的字段名称或编号列表。"""
    items = [part.strip() for part in raw.replace("，", ",").split(",") if part.strip()]
    if not items:
        if allow_empty:
            return []
        raise ValidationError(raw, "请至少选择一个字段。")
    chosen: List[str] = []
    for item in items:
        if item in columns:
            name = item
        elif item.isdigit() and 1 <= int(item) <= len(columns):
            name = columns[int(item) - 1]
        else:
            raise ValidationError(item, f"字段 '{item}' 不存在，请重新输入。")
        if name not in chosen:
            chosen.append(name)
    return chosen


def parse_key_value(raw: str) -> Tuple[str, str]:
    """解析 key=value 形式的映射文本。"""
    if "=" not in raw:
        raise ValidationError(raw, "格式错误，请使用 原始值=替换值 的形式。")
    key, value = raw.split("=", 1)
    key = key.strip()
    value = value.strip()
    if not key:
        raise ValidationError(raw, "映射的原始值不能为空。")
    return key, value


def parse_file_path(raw: str, extensions: Sequence[str]) -> str:
    """校验文件路径存在且扩展名合法，返回绝对路径。"""
    cleaned = raw.strip().strip('"').strip("'")
    if not cleaned:
        raise ValidationError(raw, "文件路径不能为空。")
    if not os.path.isfile(cleaned):
        raise ValidationError(raw, "文件不存在，请检查文件路径。")
    if os.path.splitext(cleaned)[1].lower() not in extensions:
        raise ValidationError(raw, f"文件格式不正确，仅支持：{', '.join(extensions)}。")
    return os.path.abspath(cleaned)


def parse_encoding(raw: str, default: str = "utf-8-sig") -> str:
    name = raw if raw else default
    try:
        codecs.lookup(name)
    except LookupError:
        raise ValidationError(raw, f"不支持的字符编码：{name}。") from None
    return name


def ask_choice(prompt: str, options: Sequence[Tuple[str, str]]) -> str:
    """打印选项列表并返回用户选择的取值。"""
    for index, (_, label) in enumerate(options, 1):
        print(f"  {index}. {label}")
    return ask_with_parser(prompt, lambda raw: parse_choice(raw, options))


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    return ask_with_parser(prompt, lambda raw: parse_int(raw, default, min_value, max_value))


def ask_float(prompt: str, default: Optional[float] = None, positive: bool = False) -> float:
    return ask_with_parser(prompt, lambda raw: parse_float(raw, default, positive))
