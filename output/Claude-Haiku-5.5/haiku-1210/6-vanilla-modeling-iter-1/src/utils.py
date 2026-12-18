"""Shared helpers: validation error type, navigation commands and validated user input."""

import math
from typing import Optional, Sequence

NAV_TARGETS = ("m", "0", "1", "2", "3", "4", "5", "6")


class ValidationError(Exception):
    """Validation failure whose message is shown to the user in Chinese."""

    def __init__(self, message_cn: str):
        super().__init__(message_cn)
        self.messageCN = message_cn


class NavigateTo(Exception):
    """Raised when the user types a jump command such as @3 or @m."""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def read_input(prompt: str) -> str:
    """Read one line from the user. Handles '@' jump commands globally."""
    while True:
        raw = input(prompt).strip()
        if raw.startswith("@"):
            target = raw[1:].strip().lower()
            if target in NAV_TARGETS:
                raise NavigateTo(target)
            print(f"输入错误：无效的快捷跳转指令 '{raw}'。可用指令：@m（主菜单）、@0（退出）、@1~@6（功能模块）。")
            continue
        return raw


def ask_choice(prompt: str, valid_keys: Sequence[str], default: Optional[str] = None) -> str:
    keys = list(valid_keys)
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        if raw in keys:
            return raw
        print(f"输入错误：请输入以下选项之一：{'/'.join(keys)}")


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：取值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：数值必须是有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：取值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：取值不能大于 {max_value}。")
            continue
        return value


def ask_text(prompt: str, default: Optional[str] = None, allow_empty: bool = False) -> str:
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print("输入错误：内容不能为空。")
            continue
        return raw


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = read_input(f"{prompt} {suffix}：").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是", "s"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def print_dataframe(df, max_rows: int = 50) -> None:
    if df.empty:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"...（仅显示前 {max_rows} 行，共 {len(df)} 行）")
