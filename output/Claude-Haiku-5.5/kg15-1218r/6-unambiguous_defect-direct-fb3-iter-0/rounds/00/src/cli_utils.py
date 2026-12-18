"""命令行交互工具：输入读取、输入校验与全局导航。"""
import math
import re

import pandas as pd


class NavigationRequest(Exception):
    """用户在任意输入处输入全局导航指令时抛出，用于直接切换功能。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


_NAV_PATTERN = re.compile(r"^:(m|q|h|[1-6])$", re.IGNORECASE)


def ask(prompt: str, default=None) -> str:
    """读取一行用户输入。识别全局导航指令，回车时返回默认值。"""
    hint = f"（回车默认: {default}）" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{hint}: ")
    except EOFError:
        raise NavigationRequest("q")
    raw = raw.strip()
    match = _NAV_PATTERN.match(raw)
    if match:
        raise NavigationRequest(match.group(1).lower())
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_nonempty(prompt: str, default=None) -> str:
    """读取非空字符串。"""
    while True:
        raw = ask(prompt, default)
        if raw:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    """读取整数并校验范围。"""
    while True:
        raw = ask(prompt, default)
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default=None, min_value=None, max_value=None) -> float:
    """读取浮点数并校验范围。"""
    while True:
        raw = ask(prompt, default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    """读取是/否选择。"""
    default_text = "y" if default else "n"
    while True:
        raw = ask(f"{prompt} (y/n)", default_text).lower()
        if raw in ("y", "yes", "是", "s", "shi"):
            return True
        if raw in ("n", "no", "否", "f", "fou"):
            return False
        print("输入无效：请输入 y(是) 或 n(否)。")


def ask_choice(prompt: str, options: list, default=None) -> int:
    """展示编号选项并返回所选项的 0 基索引。default 为 1 基编号。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        raw = ask(prompt, default)
        try:
            index = int(raw)
        except ValueError:
            print("输入无效：请输入选项编号。")
            continue
        if 1 <= index <= len(options):
            return index - 1
        print(f"输入无效：请输入 1 到 {len(options)} 之间的编号。")


def ask_index_list(prompt: str, options: list, allow_all: bool = True) -> list:
    """读取多个编号（逗号分隔），返回去重后的 0 基索引列表。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    tip = "，输入'全部'选择全部" if allow_all else ""
    while True:
        raw = ask(f"{prompt}（多个编号用逗号分隔{tip}）")
        if allow_all and raw.lower() in ("全部", "all", "*"):
            return list(range(len(options)))
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        if not parts:
            print("输入不能为空，请输入编号。")
            continue
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            print("输入无效：编号必须为整数。")
            continue
        if any(n < 1 or n > len(options) for n in numbers):
            print(f"输入无效：编号必须在 1 到 {len(options)} 之间。")
            continue
        result = []
        for n in numbers:
            if n - 1 not in result:
                result.append(n - 1)
        return result


def ask_column(prompt: str, columns: list) -> str:
    """从字段列表中选择一个字段名。"""
    index = ask_choice(prompt, [str(c) for c in columns])
    return columns[index]


def print_title(text: str) -> None:
    """打印分节标题。"""
    line = "=" * 60
    print(f"\n{line}\n{text}\n{line}")


def print_df(df, max_rows=50) -> None:
    """打印 DataFrame。max_rows 为 None 时打印全部行。"""
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.to_string(max_rows=max_rows))
    print()
