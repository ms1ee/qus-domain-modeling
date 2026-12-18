"""命令行交互的通用工具：输入校验、菜单显示与表格输出。"""

import math
from typing import List, Optional, Sequence

import pandas as pd

import analysis


class SwitchTo(Exception):
    """在任意交互位置请求切换到其他功能模块时抛出，由主循环捕获。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


# 任意文本输入处可用的全局命令
GLOBAL_COMMANDS = {"q": "quit", "m": "main", "h": "history"}
# 菜单选择处可直接跳转到其他功能模块的快捷字母
MODULE_SHORTCUTS = {
    "i": "import",
    "t": "transform",
    "c": "clean",
    "s": "stats",
    "e": "export",
    "h": "history",
}


def ask(prompt: str, default: Optional[str] = None, allow_global: bool = True) -> str:
    """读取一行用户输入，处理全局命令与默认值。"""
    try:
        raw = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SwitchTo("quit")
    if allow_global and raw.lower() in GLOBAL_COMMANDS:
        raise SwitchTo(GLOBAL_COMMANDS[raw.lower()])
    if raw == "" and default is not None:
        return default
    return raw


def ask_int(prompt: str, default: Optional[int] = None,
            min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt, default=None if default is None else str(default))
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default: Optional[float] = None,
              min_value: Optional[float] = None, max_value: Optional[float] = None) -> float:
    while True:
        raw = ask(prompt, default=None if default is None else str(default))
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if math.isnan(value) or math.isinf(value):
            print("输入错误：请输入有效的数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：数值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ", default="y" if default else "n").lower()
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def print_title(title: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n{title}\n{line}")


def ask_choice(options: Sequence[str], prompt: str = "请输入编号: ") -> int:
    """显示编号选项并返回从 0 开始的索引；输入 0 时返回 -1 表示返回上一级。"""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    print("  0. 返回上一级")
    while True:
        raw = ask(prompt)
        if raw.lower() in MODULE_SHORTCUTS:
            raise SwitchTo(MODULE_SHORTCUTS[raw.lower()])
        if raw == "0":
            return -1
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"输入错误：请输入 0 到 {len(options)} 之间的编号。")


def ask_column(df: pd.DataFrame, prompt: str = "请输入字段名（或编号）: ", numeric: bool = False) -> str:
    """让用户选择单个字段，可输入字段名或编号。"""
    columns = list(df.columns)
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask(prompt)
        if raw in columns:
            name = raw
        elif raw.isdigit() and 1 <= int(raw) <= len(columns):
            name = columns[int(raw) - 1]
        else:
            print("输入错误：字段不存在，请输入字段名或编号。")
            continue
        if numeric and analysis.numeric_series(df[name]) is None:
            print(f"输入错误：字段 {name} 不是数值型字段。")
            continue
        return name


def ask_columns(df: pd.DataFrame, prompt: str = "请输入字段名或编号（逗号分隔）: ",
                numeric: bool = False, min_count: int = 1) -> List[str]:
    """让用户选择多个字段，以逗号分隔。"""
    columns = list(df.columns)
    print("可选字段：")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask(prompt)
        tokens = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]
        if not tokens:
            print("输入错误：请至少选择一个字段。")
            continue
        chosen: List[str] = []
        error = None
        for token in tokens:
            if token in columns:
                name = token
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                name = columns[int(token) - 1]
            else:
                error = f"字段不存在：{token}"
                break
            if numeric and analysis.numeric_series(df[name]) is None:
                error = f"字段 {name} 不是数值型字段"
                break
            if name not in chosen:
                chosen.append(name)
        if error:
            print(f"输入错误：{error}")
            continue
        if len(chosen) < min_count:
            print(f"输入错误：至少需要选择 {min_count} 个字段。")
            continue
        return chosen


def print_df(df: Optional[pd.DataFrame], max_rows: int = 100) -> None:
    """以对齐的文本表格输出 DataFrame，超过 max_rows 时截断显示。"""
    if df is None:
        return
    if len(df) > max_rows:
        print(f"（共 {len(df)} 行，仅显示前 {max_rows} 行）")
        df = df.head(max_rows)
    if df.empty:
        print("（空表）")
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 250,
                           "display.max_colwidth", 50):
        print(df.to_string())
