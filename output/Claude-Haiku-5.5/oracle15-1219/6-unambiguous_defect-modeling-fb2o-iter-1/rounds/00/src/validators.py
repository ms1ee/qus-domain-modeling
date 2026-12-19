"""输入校验与交互式输入工具（所有错误提示均为中文）。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Sequence


class ValidationError(Exception):
    """输入或操作校验失败，message_zh 为中文提示信息。"""

    def __init__(self, message_zh: str) -> None:
        super().__init__(message_zh)
        self.message_zh = message_zh


class NavigateSignal(BaseException):
    """导航信号。target 取值："home"（返回主菜单）、"quit"（退出）或菜单序号（直接切换功能）。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


class UserInput:
    """用户原始输入及其校验结果。"""

    def __init__(self, raw_value: str, is_valid: bool = True) -> None:
        self.raw_value = raw_value
        self.is_valid = is_valid


SHORTCUT_KEYS = ("1", "2", "3", "4", "5", "6")


def read_line(prompt_text: str) -> str:
    """读取一行输入。支持全局快捷命令：/m 返回主菜单，/q 退出，/1~/6 直接切换功能。"""
    try:
        raw = input(prompt_text)
    except EOFError:
        raise NavigateSignal("quit")
    raw = raw.strip()
    if raw.startswith("/"):
        command = raw[1:].strip().lower()
        if command == "m":
            raise NavigateSignal("home")
        if command == "q":
            raise NavigateSignal("quit")
        if command in SHORTCUT_KEYS:
            raise NavigateSignal(command)
    return raw


def ask(prompt_text: str, parser: Optional[Callable[[str], Any]] = None, default: Any = None) -> Any:
    """反复提示用户直到输入通过 parser 校验。输入为空且提供了 default 时返回 default。"""
    while True:
        try:
            raw = read_line(prompt_text)
            if raw == "" and default is not None:
                return default
            if parser is None:
                return raw
            return parser(raw)
        except ValidationError as exc:
            print(f"输入有误：{exc.message_zh}，请重新输入。")


def parse_yes_no(raw: str) -> bool:
    text = raw.strip().lower()
    if text in ("y", "yes", "是"):
        return True
    if text in ("n", "no", "否"):
        return False
    raise ValidationError("请输入 y（是）或 n（否）")


def ask_yes_no(prompt_text: str, default: bool = False) -> bool:
    return ask(prompt_text, parser=parse_yes_no, default=default)


def parse_int(raw: str, name: str, min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    text = raw.strip()
    try:
        value = int(text)
    except ValueError:
        raise ValidationError(f"{name}必须是整数")
    if min_value is not None and value < min_value:
        raise ValidationError(f"{name}不能小于 {min_value}")
    if max_value is not None and value > max_value:
        raise ValidationError(f"{name}不能大于 {max_value}")
    return value


def parse_float(raw: str, name: str, min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    text = raw.strip()
    try:
        value = float(text)
    except ValueError:
        raise ValidationError(f"{name}必须是数字")
    if min_value is not None and value < min_value:
        raise ValidationError(f"{name}不能小于 {min_value}")
    if max_value is not None and value > max_value:
        raise ValidationError(f"{name}不能大于 {max_value}")
    return value


def parse_choice(raw: str, options: Dict[str, str]) -> str:
    """从选项字典（键 -> 中文说明）中解析用户输入，支持序号、键名或中文说明。"""
    text = raw.strip()
    if not text:
        raise ValidationError("请输入选项")
    keys = list(options.keys())
    if text.isdigit():
        idx = int(text)
        if 1 <= idx <= len(keys):
            return keys[idx - 1]
        raise ValidationError(f"选项序号应在 1 到 {len(keys)} 之间")
    for key, label in options.items():
        if text.lower() == key.lower() or text == label:
            return key
    raise ValidationError("请输入选项中列出的序号或名称")


def parse_column(raw: str, columns: Sequence[str]) -> str:
    """解析字段输入，支持字段名或从 1 开始的序号。"""
    text = raw.strip()
    if not text:
        raise ValidationError("字段不能为空")
    if text.isdigit():
        idx = int(text)
        if 1 <= idx <= len(columns):
            return str(columns[idx - 1])
        raise ValidationError(f"字段序号应在 1 到 {len(columns)} 之间")
    if text in columns:
        return text
    raise ValidationError(f"字段“{text}”不存在")


def parse_columns(raw: str, columns: Sequence[str], exclude: Sequence[str] = ()) -> list:
    """解析多个字段输入（逗号分隔），支持序号或字段名。"""
    tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
    if not tokens:
        raise ValidationError("请至少选择一个字段")
    result: list = []
    for token in tokens:
        column = parse_column(token, columns)
        if column in exclude:
            raise ValidationError(f"字段“{column}”不能用于本项选择")
        if column not in result:
            result.append(column)
    return result


def parse_existing_file(raw: str) -> str:
    text = raw.strip().strip('"').strip("'")
    if not text:
        raise ValidationError("文件路径不能为空")
    path = Path(text)
    if not path.is_file():
        raise ValidationError("文件不存在，请检查路径")
    return str(path)
