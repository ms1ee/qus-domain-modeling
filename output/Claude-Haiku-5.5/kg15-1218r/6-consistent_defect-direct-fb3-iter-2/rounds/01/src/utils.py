"""通用工具函数：用户输入读取与校验、文本处理。"""

import math
import re

MAX_SHEET_NAME_LENGTH = 31
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TRUE_WORDS = {"y", "yes", "是", "s"}
_FALSE_WORDS = {"n", "no", "否"}


def ask(prompt=""):
    """读取一行输入并去除首尾空白。输入流结束时退出程序。"""
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\n输入已结束，程序退出。")


def print_error(message):
    print(f"[错误] {message}")


def print_info(message):
    print(message)


def print_title(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def ask_text(prompt, allow_empty=False, default=None):
    """读取非空文本；允许空值或提供默认值时可直接回车。"""
    while True:
        raw = ask(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数并校验范围。"""
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print_error(f"输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt, positive=False):
    """读取有限浮点数；positive=True 时要求大于 0。"""
    while True:
        raw = ask(prompt)
        try:
            value = float(raw)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print_error("数值必须为有限数字。")
            continue
        if positive and value <= 0:
            print_error("输入值必须大于 0。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    """读取是/否选择。"""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {suffix}: ").lower()
        if raw == "":
            return default
        if raw in _TRUE_WORDS:
            return True
        if raw in _FALSE_WORDS:
            return False
        print_error("请输入 y(是) 或 n(否)。")


def parse_mapping(text):
    """解析 '原值=新值' 形式的映射，多组之间可用分号或逗号分隔。"""
    mapping = {}
    for item in re.split(r"[;,；，]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项 '{item}' 格式错误，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空。")
    return mapping


def sanitize_sheet_name(name, used=None):
    """将任意取值转换为合法的 Excel 工作表名称（最长 31 字符，不含 []:*?/\\，不以单引号开头结尾）。

    used 为已使用名称集合（不区分大小写），传入时保证名称唯一并会被更新。
    """
    text = _INVALID_SHEET_CHARS.sub("_", str(name))
    text = text[:MAX_SHEET_NAME_LENGTH].strip().strip("'").strip()
    if not text:
        text = "Sheet"
    if used is None:
        return text
    candidate = text
    index = 1
    while candidate.lower() in {item.lower() for item in used}:
        suffix = f"_{index}"
        candidate = text[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def sanitize_filename(name):
    """将任意取值转换为合法的文件名主体。"""
    text = _INVALID_FILENAME_CHARS.sub("_", str(name)).strip().strip(".")
    return text[:100] or "unnamed"
