"""通用命令行工具：输入校验、交互提示、控制台打印。"""
import re
import sys

import pandas as pd

MENU_COUNT = 6
_SPLIT_PATTERN = re.compile(r"[,，\s]+")


class NavigationRequest(Exception):
    """用户请求离开当前菜单时抛出。

    target 取值：
        "main"  - 返回主菜单
        "quit"  - 退出程序
        int     - 直接跳转到第 target 个（从 0 开始）主功能
    """

    def __init__(self, target):
        super().__init__(str(target))
        self.target = target


def ask(prompt):
    """读取一行输入；输入流结束时安全退出。"""
    try:
        return input(prompt).strip()
    except EOFError:
        print("\n检测到输入结束，程序退出。")
        sys.exit(0)


def print_error(message):
    print(f"[错误] {message}")


def print_info(message):
    print(f"[提示] {message}")


def ask_choice(options, title=None, allow_back=True):
    """显示编号菜单并返回所选下标（从 0 开始）；选择返回时返回 -1。

    支持命令：m 返回主菜单，#n 直接跳转到主功能 n，q 退出程序。
    """
    if title:
        print(f"\n== {title} ==")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    if allow_back:
        print("  0. 返回上一级")
    print("  [命令] m=返回主菜单  #n=直接跳转到主功能n  q=退出程序")
    while True:
        raw = ask("请输入功能编号: ").lower()
        if raw == "q":
            raise NavigationRequest("quit")
        if raw == "m":
            raise NavigationRequest("main")
        if raw.startswith("#"):
            num = raw[1:]
            if num.isdigit() and 1 <= int(num) <= MENU_COUNT:
                raise NavigationRequest(int(num) - 1)
            print_error(f"跳转命令无效，请输入 #1 到 #{MENU_COUNT} 之间的编号。")
            continue
        if raw.isdigit():
            num = int(raw)
            if allow_back and num == 0:
                return -1
            if 1 <= num <= len(options):
                return num - 1
        print_error("输入无效，请输入菜单中存在的编号。")


def ask_int(prompt, min_value=None, max_value=None, default=None):
    """读取整数并校验范围。"""
    while True:
        hint = f"（默认 {default}）" if default is not None else ""
        raw = ask(f"{prompt}{hint}: ")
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


def ask_yes_no(prompt, default=False):
    """读取是/否选择。"""
    hint = "(y/n，默认 y)" if default else "(y/n，默认 n)"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_text(prompt, default=None, allow_empty=False):
    """读取文本。default 不为 None 时，空输入返回默认值。"""
    while True:
        hint = f"（默认 {default}）" if default is not None else ""
        raw = ask(f"{prompt}{hint}: ")
        if raw == "":
            if default is not None:
                return default
            if allow_empty:
                return ""
            print_error("输入不能为空，请重新输入。")
            continue
        return raw


def ask_option(prompt, choices):
    """choices 为 (代码, 显示名称) 列表，返回所选代码。"""
    print(f"{prompt}:")
    for i, (_, label) in enumerate(choices, 1):
        print(f"  {i}. {label}")
    while True:
        raw = ask("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1][0]
        print_error("请输入列表中的有效编号。")


def ask_column(columns, prompt):
    """选择单个字段，支持编号或字段名。"""
    columns = list(columns)
    if not columns:
        raise ValueError("当前没有可选字段。")
    print(f"{prompt}:")
    for i, col in enumerate(columns, 1):
        print(f"  {i}. {col}")
    while True:
        raw = ask("请输入字段编号或字段名: ")
        if raw.isdigit() and 1 <= int(raw) <= len(columns):
            return columns[int(raw) - 1]
        if raw in columns:
            return raw
        print_error("字段不存在，请重新输入。")


def ask_multi_select(items, prompt, min_count=1):
    """多选：输入编号或名称（逗号分隔），输入 * 表示全部，min_count=0 时允许直接回车。"""
    items = list(items)
    if not items:
        raise ValueError("当前没有可选项。")
    print(f"{prompt}（多个用逗号分隔，* 表示全部）:")
    for i, item in enumerate(items, 1):
        print(f"  {i}. {item}")
    while True:
        raw = ask("请输入: ")
        if raw == "" and min_count == 0:
            return []
        if raw == "*":
            selected = items[:]
        else:
            tokens = [t for t in _SPLIT_PATTERN.split(raw) if t]
            selected = []
            error = None
            for token in tokens:
                if token.isdigit() and 1 <= int(token) <= len(items):
                    name = items[int(token) - 1]
                elif token in items:
                    name = token
                else:
                    error = f"“{token}” 不存在，请重新输入。"
                    break
                if name not in selected:
                    selected.append(name)
            if error:
                print_error(error)
                continue
        if len(selected) < min_count:
            print_error(f"至少需要选择 {min_count} 项。")
            continue
        return selected


def print_table(df, max_rows=50):
    """打印 DataFrame（最多 max_rows 行）。"""
    if df is None or len(df.columns) == 0:
        print("（无数据）")
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.unicode.east_asian_width", True):
        print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def print_dict(data, indent=0):
    """递归打印字典结果。"""
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 1)
        elif isinstance(value, pd.DataFrame):
            print(f"{pad}{key}:")
            print_table(value)
        else:
            print(f"{pad}{key}: {value}")
