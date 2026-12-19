"""Console helpers: validated prompts, numbered menus, navigation and table printing."""

import os
import re
from typing import List, Optional, Sequence

import pandas as pd


class NavigateTo(Exception):
    """Raised when the user asks to jump directly to another location.

    target is "main" for the main menu, or "1".."6" for a functional module.
    """

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


_MAIN_RE = re.compile(r"^(m|M|主菜单)$")
_JUMP_RE = re.compile(r"^[gG]([1-6])$")


def read_input(prompt: str) -> str:
    """Read one line of user input.

    Typing 'm' returns to the main menu; typing 'g1'..'g6' switches directly
    to the corresponding functional module, from any menu.
    """
    raw = input(prompt).strip()
    if _MAIN_RE.match(raw):
        raise NavigateTo("main")
    jump = _JUMP_RE.match(raw)
    if jump:
        raise NavigateTo(jump.group(1))
    return raw


def print_title(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def prompt_choice(title: str, options: Sequence[str], allow_back: bool = True,
                  back_label: str = "返回") -> Optional[int]:
    """Show numbered options and return the 0-based index chosen.

    Returns None when the back option (0) is chosen.
    """
    print(f"\n--- {title} ---")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    if allow_back:
        print(f"  0. {back_label}")
    print("  提示：输入 m 返回主菜单，输入 g1~g6 直接切换功能模块")
    low = 0 if allow_back else 1
    high = len(options)
    while True:
        raw = read_input(f"请输入选项编号 [{low}-{high}]: ")
        try:
            value = int(raw)
        except ValueError:
            print(f"输入无效，请输入 {low} 到 {high} 之间的整数编号。")
            continue
        if value == 0 and allow_back:
            return None
        if 1 <= value <= high:
            return value - 1
        print(f"输入无效，请输入 {low} 到 {high} 之间的整数编号。")


def prompt_multi_choice(title: str, options: Sequence[str],
                        allow_back: bool = True) -> Optional[List[int]]:
    """Let the user pick several options (e.g. '1,3,5' or 'all').

    Returns a list of 0-based indices, or None when the user goes back.
    """
    print(f"\n--- {title} ---")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    if allow_back:
        print("  0. 返回")
    print("  提示：可输入多个编号（如 1,3,5），或输入 all 选择全部")
    while True:
        raw = read_input("请输入编号: ").lower()
        if allow_back and raw == "0":
            return None
        if raw in ("all", "全部"):
            return list(range(len(options)))
        parts = [p for p in re.split(r"[,，\s]+", raw) if p]
        try:
            indices = [int(p) - 1 for p in parts]
        except ValueError:
            print("输入无效，请输入数字编号，多个编号用逗号分隔。")
            continue
        if not indices or any(i < 0 or i >= len(options) for i in indices):
            print(f"输入超出范围，请输入 1 到 {len(options)} 之间的编号。")
            continue
        unique: List[int] = []
        for i in indices:
            if i not in unique:
                unique.append(i)
        return unique


def prompt_int(prompt: str, min_value: Optional[int] = None,
               max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入无效，请输入整数。")
            continue
        if (min_value is not None and value < min_value) or \
                (max_value is not None and value > max_value):
            low = "不限" if min_value is None else str(min_value)
            high = "不限" if max_value is None else str(max_value)
            print(f"输入超出允许范围（{low} ~ {high}），请重新输入。")
            continue
        return value


def prompt_text(prompt: str, allow_empty: bool = False, default: Optional[str] = None) -> str:
    while True:
        raw = read_input(prompt)
        if raw:
            return raw
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("输入不能为空，请重新输入。")


def prompt_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    while True:
        raw = read_input(f"{prompt} (y/n): ").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y（是）或 n（否）。")


def prompt_path(prompt: str, suffixes: Optional[Sequence[str]] = None,
                must_exist: bool = True) -> str:
    while True:
        raw = read_input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("路径不能为空，请重新输入。")
            continue
        if suffixes and os.path.splitext(raw)[1].lower() not in [s.lower() for s in suffixes]:
            print(f"文件格式不支持，请输入以下格式之一：{', '.join(suffixes)}")
            continue
        if must_exist and not os.path.isfile(raw):
            print("文件不存在，请检查路径后重新输入。")
            continue
        return raw


def print_df(df: pd.DataFrame, max_rows: int = 20) -> None:
    if df is None:
        print("(无数据)")
        return
    with pd.option_context("display.max_columns", None, "display.width", 200,
                           "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
