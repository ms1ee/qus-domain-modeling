"""命令行输入校验工具，所有错误提示均为中文。"""
from __future__ import annotations

import codecs
import math
import os


class JumpRequest(Exception):
    """用户在任意输入处输入 /编号 时抛出，用于直接跳转到其他功能。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def read_input(prompt: str) -> str:
    """读取一行输入并去除首尾空白；识别 /编号 跳转指令。"""
    while True:
        text = input(prompt).strip()
        if text.startswith("/"):
            target = text[1:].strip()
            if target.isdigit():
                raise JumpRequest(target)
            print("跳转指令格式错误，请使用 /编号 的形式，例如 /3。")
            continue
        return text


def ask_choice(prompt: str, options: dict, show: bool = True) -> str:
    """让用户从给定编号中选择一项，返回选中的键。"""
    if show:
        for key, label in options.items():
            print(f"  {key}. {label}")
    keys = list(options.keys())
    while True:
        text = read_input(prompt)
        if text in options:
            return text
        print(f"输入无效：请输入 {'、'.join(keys)} 中的一个编号。")


def _range_error(value, minimum, maximum) -> str | None:
    if minimum is not None and value < minimum:
        return f"输入无效：数值不能小于 {minimum}。"
    if maximum is not None and value > maximum:
        return f"输入无效：数值不能大于 {maximum}。"
    return None


def ask_int(prompt: str, minimum=None, maximum=None, default=None) -> int:
    """读取整数；输入为空且提供了默认值时返回默认值。"""
    while True:
        text = read_input(prompt)
        if text == "" and default is not None:
            return int(default)
        try:
            value = int(text)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        error = _range_error(value, minimum, maximum)
        if error:
            print(error)
            continue
        return value


def ask_optional_int(prompt: str, minimum=None, maximum=None) -> int | None:
    """读取可选整数；直接回车返回 None。"""
    while True:
        text = read_input(prompt)
        if text == "":
            return None
        try:
            value = int(text)
        except ValueError:
            print("输入无效：请输入整数或直接回车。")
            continue
        error = _range_error(value, minimum, maximum)
        if error:
            print(error)
            continue
        return value


def ask_float(prompt: str, minimum=None, maximum=None, exclusive_min: bool = False) -> float:
    """读取有限的浮点数。"""
    while True:
        text = read_input(prompt)
        try:
            value = float(text)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if exclusive_min and minimum is not None and value <= minimum:
            print(f"输入无效：数值必须大于 {minimum}。")
            continue
        error = _range_error(value, None if exclusive_min else minimum, maximum)
        if error:
            print(error)
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """读取是/否选择。"""
    while True:
        text = read_input(f"{prompt} (y/n)：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y（是）或 n（否）。")


def ask_text(prompt: str, default: str = "") -> str:
    """读取文本，允许为空；为空时返回默认值。"""
    text = read_input(prompt)
    return text if text != "" else default


def ask_nonempty(prompt: str) -> str:
    """读取非空文本。"""
    while True:
        text = read_input(prompt)
        if text:
            return text
        print("输入不能为空，请重新输入。")


def _clean_path(text: str) -> str:
    return os.path.abspath(os.path.expanduser(text.strip().strip('"').strip("'")))


def ask_existing_file(prompt: str) -> str:
    """读取一个已存在的文件路径。"""
    while True:
        text = ask_nonempty(prompt)
        path = _clean_path(text)
        if os.path.isfile(path):
            return path
        print("输入无效：文件不存在，请重新输入。")


def ask_directory(prompt: str, default: str) -> str:
    """读取输出目录（不存在时由导出模块创建）。"""
    text = read_input(prompt)
    if text == "":
        text = default
    return _clean_path(text)


def ask_encoding(prompt: str, default: str = "utf-8-sig") -> str:
    """读取并校验文本编码名称。"""
    while True:
        text = read_input(prompt) or default
        try:
            codecs.lookup(text)
            return text
        except LookupError:
            print("输入无效：不支持的编码格式，例如 utf-8、utf-8-sig、gbk。")


def resolve_column(text: str, columns: list[str]) -> str | None:
    """根据字段名或从 1 开始的序号解析字段，失败返回 None。"""
    if text in columns:
        return text
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(columns):
            return columns[index - 1]
    return None


def ask_column(prompt: str, columns: list[str]) -> str:
    """读取一个字段（可输入字段名或序号）。"""
    if not columns:
        raise ValueError("没有可选择的字段。")
    while True:
        text = read_input(prompt)
        column = resolve_column(text, columns)
        if column is not None:
            return column
        print("输入无效：请输入正确的字段名或序号。")


def ask_columns(prompt: str, columns: list[str], exclude=()) -> list[str]:
    """读取多个字段（逗号分隔，可输入字段名或序号）。"""
    if not columns:
        raise ValueError("没有可选择的字段。")
    while True:
        text = read_input(prompt)
        parts = [p.strip() for p in text.split(",") if p.strip()]
        if not parts:
            print("输入无效：至少选择一个字段。")
            continue
        resolved: list[str] = []
        bad = None
        for part in parts:
            column = resolve_column(part, columns)
            if column is None or column in exclude:
                bad = part
                break
            if column not in resolved:
                resolved.append(column)
        if bad is not None:
            print(f"输入无效：字段“{bad}”不存在或不可选，请重新输入。")
            continue
        return resolved


def parse_mapping(text: str) -> dict:
    """解析 原值=新值 形式的映射，多组用英文逗号分隔。"""
    result: dict[str, str] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射项格式错误：“{part}”，应为 原值=新值。")
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        result[key] = value
    if not result:
        raise ValueError("映射关系不能为空。")
    return result


def ask_mapping(prompt: str) -> dict:
    """读取枚举值映射关系。"""
    while True:
        text = read_input(prompt)
        try:
            return parse_mapping(text)
        except ValueError as exc:
            print(f"输入无效：{exc}")
