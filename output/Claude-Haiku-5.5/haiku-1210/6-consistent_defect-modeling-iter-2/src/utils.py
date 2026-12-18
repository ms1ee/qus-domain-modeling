"""通用工具函数：用户输入读取与校验、工作表名与文件名处理。"""
from __future__ import annotations

import codecs
import math
import re

BACK_COMMANDS = ("m", "M")
INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_SHEET_NAME_LENGTH = 31
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


class NavigationRequest(Exception):
    """用户请求切换菜单。target 为 None 表示返回主菜单，否则为主菜单编号（从 1 开始）。"""

    def __init__(self, target=None):
        super().__init__("navigation request")
        self.target = target


def read_input(prompt_text: str = "") -> str:
    """读取一行输入。输入 m 返回主菜单，输入 @编号 直接切换到对应功能。"""
    raw = input(prompt_text).strip()
    if raw in BACK_COMMANDS:
        raise NavigationRequest(None)
    if raw.startswith("@") and raw[1:].isdigit():
        raise NavigationRequest(int(raw[1:]))
    return raw


def prompt_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = read_input(prompt)
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def prompt_int(prompt: str, default=None, minimum=None, maximum=None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入无效：数值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入无效：数值不能大于 {maximum}。")
            continue
        return value


def prompt_float(prompt: str, minimum=None, strict: bool = False) -> float:
    while True:
        raw = read_input(prompt)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数值。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数值。")
            continue
        if minimum is not None:
            if strict and value <= minimum:
                print(f"输入无效：数值必须大于 {minimum}。")
                continue
            if not strict and value < minimum:
                print(f"输入无效：数值不能小于 {minimum}。")
                continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "是" if default else "否"
    while True:
        raw = read_input(f"{prompt} (y/n，回车默认{hint}): ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def parse_key_value(raw: str):
    """解析 key=value 形式的映射输入。"""
    if "=" not in raw:
        raise ValueError("映射格式错误：请使用 key=value 的形式。")
    key, value = raw.split("=", 1)
    key = key.strip()
    value = value.strip()
    if not key:
        raise ValueError("映射格式错误：键不能为空。")
    return key, value


def is_legal_sheet_name(name) -> bool:
    """检查取值能否直接作为 Excel 工作表名。"""
    text = str(name)
    if not text.strip():
        return False
    if len(text) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(text):
        return False
    if text.startswith("'") or text.endswith("'"):
        return False
    return True


def legal_sheet_name(name, existing=()) -> str:
    """将任意取值转换为合法工作表名，并避免与已有名称重复。"""
    text = INVALID_SHEET_CHARS.sub("_", str(name)).strip().strip("'")
    if not text:
        text = "Sheet"
    text = text[:MAX_SHEET_NAME_LENGTH]
    base = text
    existing_lower = {str(e).lower() for e in existing}
    index = 2
    while text.lower() in existing_lower:
        suffix = f"_{index}"
        text = base[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    return text


def safe_file_name(name) -> str:
    text = INVALID_FILE_CHARS.sub("_", str(name)).strip()
    return text[:120] or "unnamed"


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError as exc:
        raise ValueError(f"不支持的编码：{encoding}") from exc
    return encoding


def validate_delimiter(delimiter: str) -> str:
    if len(delimiter) != 1 or delimiter in ("\n", "\r"):
        raise ValueError("分隔符必须为单个字符（不能为换行符）。")
    return delimiter
