"""命令行交互与输入校验工具。所有提示与错误信息均为中文。"""

import os
import re

import pandas as pd

from analysis import to_numeric_series

MODULE_KEYS = ["import", "format", "clean", "analysis", "export", "history"]


class ValidationError(Exception):
    """用户输入或操作条件校验失败，message_zh 为中文提示。"""

    def __init__(self, message_zh: str):
        super().__init__(message_zh)
        self.message_zh = message_zh


class MenuJump(Exception):
    """用户请求直接切换菜单。target 为 'main'、模块键或 'quit'。"""

    def __init__(self, target: str):
        super().__init__(target)
        self.target = target


def _handle_global(raw: str) -> None:
    cmd = raw.lower()
    if cmd == "m":
        raise MenuJump("main")
    if cmd == "q":
        raise MenuJump("quit")
    if cmd.startswith("@") and cmd[1:].isdigit():
        idx = int(cmd[1:])
        if 1 <= idx <= len(MODULE_KEYS):
            raise MenuJump(MODULE_KEYS[idx - 1])
        raise ValidationError("模块编号应在 @1 到 @6 之间。")


def read_input(prompt: str) -> str:
    """读取一行输入，处理全局快捷命令（m/q/@N），非法快捷命令会重新提示。"""
    while True:
        try:
            raw = input(prompt).strip()
        except EOFError:
            print()
            print("检测到输入结束，程序退出。")
            raise SystemExit(0)
        try:
            _handle_global(raw)
        except ValidationError as exc:
            print(f"输入无效：{exc.message_zh}")
            continue
        return raw


def ask_menu(title: str, options: list, zero_text: str = "返回主菜单") -> int:
    """显示菜单并返回所选编号（0 表示返回）。"""
    print(f"\n========== {title} ==========")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print(f"  0. {zero_text}")
    print("  快捷命令：@1~@6 直接切换功能模块 | m 返回主菜单 | q 退出程序")
    while True:
        raw = read_input("请输入选项编号: ")
        if raw.isdigit() and 0 <= int(raw) <= len(options):
            return int(raw)
        print(f"输入无效：请输入 0 到 {len(options)} 之间的数字。")


def ask_option(title: str, options: list) -> str:
    """显示选项列表（元素为 (键, 标签)），返回所选项的键。"""
    print(f"--- {title} ---")
    for i, (_, label) in enumerate(options, 1):
        print(f"  {i}. {label}")
    while True:
        raw = read_input("请输入编号: ")
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        print(f"输入无效：请输入 1 到 {len(options)} 之间的编号。")


def ask_text(prompt: str, default: str = "", allow_empty: bool = True) -> str:
    """读取文本；输入为空时返回 default（若有），否则按 allow_empty 决定是否重试。"""
    while True:
        raw = read_input(prompt)
        if raw == "":
            if default:
                return default
            if allow_empty:
                return ""
            print("输入无效：该项不能为空。")
            continue
        return raw


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    while True:
        raw = read_input(prompt).lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效：请输入 y 或 n。")


def ask_int(prompt: str, default=None, min_value=None, max_value=None) -> int:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return default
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


def ask_optional_int(prompt: str, min_value=None, max_value=None):
    """输入为空返回 None，否则返回校验后的整数。"""
    while True:
        raw = read_input(prompt)
        if raw == "":
            return None
        try:
            value = int(raw)
        except ValueError:
            print("输入无效：请输入整数或留空。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入无效：数值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, default=None, min_value=None) -> float:
    while True:
        raw = read_input(prompt)
        if raw == "" and default is not None:
            return float(default)
        try:
            value = float(raw)
        except ValueError:
            print("输入无效：请输入数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入无效：数值不能小于 {min_value}。")
            continue
        return value


def ask_path(prompt: str, extensions=None, must_exist: bool = True) -> str:
    """读取文件路径，校验扩展名（小写）与存在性，返回绝对路径。"""
    while True:
        raw = read_input(prompt).strip().strip('"').strip("'")
        if not raw:
            print("输入无效：路径不能为空。")
            continue
        if extensions and os.path.splitext(raw)[1].lower() not in extensions:
            print(f"输入无效：文件类型必须为 {', '.join(extensions)}。")
            continue
        if must_exist and not os.path.isfile(raw):
            print("输入无效：文件不存在，请重新输入。")
            continue
        return os.path.abspath(raw)


def resolve_column(df: pd.DataFrame, token: str):
    """按字段名或字段编号（从 1 开始）解析字段，失败返回 None。"""
    if token in df.columns:
        return token
    if token.isdigit():
        idx = int(token)
        if 1 <= idx <= len(df.columns):
            return str(df.columns[idx - 1])
    return None


def _check_column(df, col, numeric, exclude):
    if col in exclude:
        return f"字段「{col}」不能用于此项操作。"
    if numeric and to_numeric_series(df[col]) is None:
        return f"字段「{col}」不是数值型字段。"
    return None


def ask_column(df, prompt: str, numeric: bool = False, exclude=(), allow_empty: bool = False) -> str:
    while True:
        raw = read_input(prompt)
        if raw == "" and allow_empty:
            return ""
        col = resolve_column(df, raw) if raw else None
        if col is None:
            print(f"输入无效：字段「{raw}」不存在，请重新输入（可输入字段名或编号）。")
            continue
        err = _check_column(df, col, numeric, exclude)
        if err:
            print(f"输入无效：{err}")
            continue
        return col


def ask_columns(df, prompt: str, numeric: bool = False, exclude=(), allow_empty: bool = False) -> list:
    while True:
        raw = read_input(prompt)
        if raw == "":
            if allow_empty:
                return []
            print("输入无效：请至少选择一个字段。")
            continue
        tokens = [t.strip() for t in re.split(r"[,，]", raw) if t.strip()]
        cols = []
        error = None
        for token in tokens:
            col = resolve_column(df, token)
            if col is None:
                error = f"字段「{token}」不存在。"
                break
            error = _check_column(df, col, numeric, exclude)
            if error:
                break
            if col not in cols:
                cols.append(col)
        if error:
            print(f"输入无效：{error}")
            continue
        if not cols and not allow_empty:
            print("输入无效：请至少选择一个字段。")
            continue
        return cols


def print_table(df: pd.DataFrame, max_rows: int = 50) -> None:
    if df is None or len(df) == 0:
        print("（无数据）")
        return
    print(df.head(max_rows).to_string(index=False))
    if len(df) > max_rows:
        print(f"...（共 {len(df)} 行，仅显示前 {max_rows} 行）")
