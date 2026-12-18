"""命令行输入输出与输入校验工具。"""
import math
import re

import pandas as pd

COMMAND_MAIN = "/m"
COMMAND_QUIT = "/q"
MODULE_COMMAND_PATTERN = re.compile(r"^/([1-6])$")
YES_WORDS = {"y", "yes", "是", "s"}
NO_WORDS = {"n", "no", "否"}


class NavigationSignal(Exception):
    """导航类异常的基类。"""


class NavigateMain(NavigationSignal):
    """用户请求返回主菜单。"""


class NavigateModule(NavigationSignal):
    """用户请求直接切换到某个功能模块。"""

    def __init__(self, index: str):
        super().__init__(index)
        self.index = index


class QuitApp(NavigationSignal):
    """用户请求退出程序。"""


def ask(prompt: str = "") -> str:
    """读取一行输入，并处理全局导航命令。"""
    raw = input(prompt).strip()
    lowered = raw.lower()
    if lowered == COMMAND_MAIN:
        raise NavigateMain()
    if lowered == COMMAND_QUIT:
        raise QuitApp()
    found = MODULE_COMMAND_PATTERN.match(lowered)
    if found:
        raise NavigateModule(found.group(1))
    return raw


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw or allow_empty:
            return raw
        print("输入错误：内容不能为空，请重新输入。")


def ask_int(prompt: str, minimum: int | None = None, maximum: int | None = None,
            default: int | None = None) -> int:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("输入错误：请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print(f"输入错误：输入值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt: str, minimum: float | None = None, default: float | None = None) -> float:
    while True:
        raw = ask(prompt)
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("输入错误：请输入有效的数值。")
            continue
        if not math.isfinite(value):
            print("输入错误：数值必须为有限值。")
            continue
        if minimum is not None and value < minimum:
            print(f"输入错误：输入值不能小于 {minimum}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool | None = None) -> bool:
    hint = ""
    if default is True:
        hint = " [默认: 是]"
    elif default is False:
        hint = " [默认: 否]"
    while True:
        raw = ask(f"{prompt}(是/否){hint}: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in YES_WORDS:
            return True
        if raw in NO_WORDS:
            return False
        print("输入错误：请输入 是/否（或 y/n）。")


def ask_choice(prompt: str, options: list[tuple[str, str]]) -> str:
    """显示编号选项，返回用户所选选项的值。"""
    for index, (_, label) in enumerate(options, start=1):
        print(f"  {index}. {label}")
    while True:
        raw = ask(prompt)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print("输入错误：请输入有效的选项编号。")


def print_columns(columns) -> None:
    print("可选字段：")
    for index, name in enumerate(list(columns), start=1):
        print(f"  {index}. {name}")


def ask_columns(prompt: str, columns, allow_all: bool = False) -> list[str]:
    """支持按名称或编号选择一个或多个字段。"""
    columns = list(columns)
    while True:
        raw = ask(prompt)
        if allow_all and raw.lower() in ("all", "全部"):
            return list(columns)
        tokens = [token.strip() for token in raw.split(",") if token.strip()]
        if not tokens:
            print("输入错误：请至少选择一个字段。")
            continue
        selected: list[str] = []
        error = None
        for token in tokens:
            if token in columns:
                column = token
            elif token.isdigit() and 1 <= int(token) <= len(columns):
                column = columns[int(token) - 1]
            else:
                error = f"字段 '{token}' 不存在，请重新输入。"
                break
            if column not in selected:
                selected.append(column)
        if error:
            print(f"输入错误：{error}")
            continue
        return selected


def ask_column(prompt: str, columns) -> str:
    """选择单个字段。"""
    while True:
        selected = ask_columns(prompt, columns)
        if len(selected) == 1:
            return selected[0]
        print("输入错误：仅能选择一个字段。")


def print_title(title: str) -> None:
    print(f"\n========== {title} ==========")


def print_table(df: pd.DataFrame, max_rows: int | None = None) -> None:
    if df is None or df.empty:
        print("(无数据)")
        return
    shown = df.head(max_rows) if max_rows else df
    print(shown.to_string(index=False))
    if max_rows and len(df) > max_rows:
        print(f"... 共 {len(df)} 行，仅显示前 {max_rows} 行")
