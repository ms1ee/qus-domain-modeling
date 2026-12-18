"""命令行交互与输入校验工具。"""

import math
import re
from typing import Any, List, Sequence, Tuple


class MenuJump(Exception):
    """菜单跳转信号。target 取值：main（主菜单）、quit（退出）、1~6（切换到对应功能）。"""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """读取用户输入并去除首尾空白。支持全局命令：m 返回主菜单，q 退出，:1~:6 直接切换功能。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == "m":
        raise MenuJump("main")
    if lowered == "q":
        raise MenuJump("quit")
    if len(raw) == 2 and raw[0] == ":" and raw[1] in "123456":
        raise MenuJump(raw[1])
    return raw


def clean_path(raw: str) -> str:
    """清理用户输入的文件路径（去除首尾引号和空白）。"""
    return raw.strip().strip('"').strip("'").strip()


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_menu(title: str, options: Sequence[Tuple[str, str]]) -> None:
    print_title(title)
    for key, label in options:
        print(f"  {key}. {label}")
    print("  [提示] 输入 m 返回主菜单，q 退出程序，:1~:6 直接切换到对应功能")


def prompt_int(prompt: str, default: Any = None, min_value: Any = None, max_value: Any = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return int(default)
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


def prompt_float(prompt: str, default: Any = None, min_value: Any = None, max_value: Any = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入无效：请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def prompt_text(prompt: str, default: str = None, allow_empty: bool = True) -> str:
    while True:
        raw = ask(prompt)
        if raw == "":
            if default is not None:
                return default
            if not allow_empty:
                print("输入不能为空，请重新输入。")
                continue
            return ""
        return raw


def prompt_option(prompt: str, options: Sequence[Tuple[str, str]], default: str = None) -> str:
    """options 为 (值, 标签) 列表。用户可输入编号或值，返回选中的值。"""
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        for value, _ in options:
            if raw == value:
                return value
        print("输入无效：请输入列表中的编号。")


def _print_columns(columns: List[Any]) -> None:
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")


def _match_column(token: str, columns: List[Any]) -> Any:
    for col in columns:
        if str(col) == token:
            return col
    if token.isdigit() and 1 <= int(token) <= len(columns):
        return columns[int(token) - 1]
    return None


def prompt_columns(prompt: str, columns: Sequence[Any], allow_all: bool = False, allow_empty: bool = False) -> List[Any]:
    """选择一个或多个字段，支持编号或名称，逗号分隔。"""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选择的字段")
    _print_columns(columns)
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() in ("all", "全部"):
            return columns
        if raw == "" and allow_empty:
            return []
        selected: List[Any] = []
        valid = True
        for token in re.split(r"[,，]", raw):
            token = token.strip()
            if not token:
                continue
            item = _match_column(token, columns)
            if item is None:
                print(f"输入无效：字段不存在 -> {token}")
                valid = False
                break
            if item not in selected:
                selected.append(item)
        if valid and selected:
            return selected
        if valid:
            print("输入无效：至少选择一个字段。")


def prompt_column(prompt: str, columns: Sequence[Any]) -> Any:
    """选择单个字段。"""
    columns = list(columns)
    if not columns:
        raise ValueError("没有可选择的字段")
    _print_columns(columns)
    while True:
        raw = ask(prompt)
        item = _match_column(raw, columns) if raw else None
        if item is not None:
            return item
        print("输入无效：请输入字段编号或字段名称。")
