"""Console input/output helpers with validation and Chinese prompts."""
import math
import re
from typing import List, Optional, Sequence, Tuple

import pandas as pd


class BackToMainMenu(Exception):
    """用户输入 q，返回主菜单。"""


class SwitchFunction(Exception):
    """用户输入 f<编号>，直接切换到其他功能。"""

    def __init__(self, number: int):
        super().__init__(number)
        self.number = number


class ExitProgram(Exception):
    """用户退出程序或标准输入结束。"""


_SWITCH_PATTERN = re.compile(r"^f(\d+)$", re.IGNORECASE)


def read_input(prompt: str, allow_nav: bool = True) -> str:
    """读取一行输入。allow_nav 为真时，支持 q（返回主菜单）与 f<编号>（直接切换功能）。"""
    try:
        raw = input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()
    text = raw.strip()
    if allow_nav:
        if text.lower() == "q":
            raise BackToMainMenu()
        match = _SWITCH_PATTERN.match(text)
        if match:
            raise SwitchFunction(int(match.group(1)))
    return text


def print_error(message: str) -> None:
    print(f"【错误】{message}")


def print_info(message: str) -> None:
    print(message)


def print_df(df: pd.DataFrame, max_rows: int = 20, index: bool = False) -> None:
    if df is None or df.empty:
        print_info("（无数据）")
        return
    total = len(df)
    print(df.head(max_rows).to_string(index=index))
    if total > max_rows:
        print_info(f"（仅显示前 {max_rows} 行，共 {total} 行）")


def _build_prompt(prompt: str, default=None) -> str:
    hint = f"（默认：{default}）" if default is not None else ""
    return f"{prompt}{hint}："


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        text = read_input(_build_prompt(prompt))
        if text or allow_empty:
            return text
        print_error("输入不能为空，请重新输入。")


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        text = read_input(_build_prompt(prompt, default))
        if text == "" and default is not None:
            return int(default)
        try:
            value = int(text)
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


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None) -> float:
    while True:
        text = read_input(_build_prompt(prompt, default))
        if text == "" and default is not None:
            return float(default)
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数字。")
            continue
        if not math.isfinite(value):
            print_error("请输入有限的数字。")
            continue
        if min_value is not None and value < min_value:
            print_error(f"输入值不能小于 {min_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    while True:
        text = read_input(f"{prompt}（{hint}）：").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y（是）或 n（否）。")


def ask_path(prompt: str) -> str:
    while True:
        text = read_input(_build_prompt(prompt)).strip().strip('"').strip("'")
        if text:
            return text
        print_error("路径不能为空，请重新输入。")


def parse_index_list(text: str, count: int) -> List[int]:
    """解析形如 '1,3,5' 或 'all' 的编号列表，返回从 0 开始的索引。"""
    text = text.strip()
    if text.lower() in ("all", "全部", "*"):
        return list(range(count))
    result: List[int] = []
    for part in re.split(r"[,，\s]+", text):
        if not part:
            continue
        if not part.isdigit():
            raise ValueError(f"“{part}”不是有效的编号。")
        number = int(part)
        if not 1 <= number <= count:
            raise ValueError(f"编号 {number} 超出范围（1-{count}）。")
        if number - 1 not in result:
            result.append(number - 1)
    if not result:
        raise ValueError("未输入有效的编号。")
    return result


def ask_index_list(prompt: str, count: int) -> List[int]:
    while True:
        text = read_input(_build_prompt(prompt))
        try:
            return parse_index_list(text, count)
        except ValueError as exc:
            print_error(str(exc))


def pick_option(title: str, options: Sequence[Tuple[str, str]]) -> Optional[str]:
    """展示编号菜单，返回所选项的 key；输入 0 返回 None。"""
    print(f"\n==== {title} ====")
    for idx, (_, label) in enumerate(options, 1):
        print(f"  {idx}. {label}")
    print("  0. 返回上一级")
    print("  提示：输入 q 返回主菜单，输入 f<功能编号> 直接切换功能")
    while True:
        text = read_input("请选择操作编号：")
        if text == "0":
            return None
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1][0]
        print_error("无效的操作编号，请重新输入。")
