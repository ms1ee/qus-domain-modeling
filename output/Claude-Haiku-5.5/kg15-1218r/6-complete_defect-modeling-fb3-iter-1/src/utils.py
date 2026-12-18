"""Shared console helpers: input validation with Chinese prompts and display utilities."""

import os
import re

import pandas as pd


class MenuSwitch(Exception):
    """Raised when the user jumps directly to another main function (for example '#3')."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


class UserCancel(Exception):
    """Raised when the user enters '!' to cancel the current operation."""


CANCEL_TOKEN = "!"


def print_title(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)


def print_info(message):
    print(message)


def print_error(message):
    print(f"【错误】{message}")


def _raw_input(prompt):
    try:
        text = input(prompt)
    except EOFError:
        raise SystemExit("\n检测到输入结束，程序已退出。")
    text = text.strip()
    if text == CANCEL_TOKEN:
        raise UserCancel()
    return text


def ask_text(prompt, allow_empty=False, default=None):
    """Ask for a non-empty text unless allow_empty / default is given."""
    while True:
        text = _raw_input(prompt)
        if text:
            return text
        if default is not None:
            return default
        if allow_empty:
            return ""
        print_error("输入不能为空，请重新输入（输入 ! 可取消操作）。")


def ask_int(prompt, minimum=None, maximum=None, default=None):
    while True:
        text = _raw_input(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print_error("请输入有效的整数。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def ask_float(prompt, minimum=None, maximum=None, default=None):
    while True:
        text = _raw_input(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print_error("请输入有效的数值。")
            continue
        if value != value or value in (float("inf"), float("-inf")):
            print_error("请输入有限的数值。")
            continue
        if minimum is not None and value < minimum:
            print_error(f"输入值不能小于 {minimum}。")
            continue
        if maximum is not None and value > maximum:
            print_error(f"输入值不能大于 {maximum}。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    while True:
        text = _raw_input(f"{prompt} (y/n) ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print_error("请输入 y 或 n。")


def ask_choice(prompt, choices):
    """Let the user pick one option by number or by exact text."""
    choices = [str(c) for c in choices]
    if not choices:
        raise ValueError("没有可选项。")
    for i, choice in enumerate(choices, 1):
        print(f"  {i}. {choice}")
    while True:
        text = _raw_input(prompt)
        if text.isdigit() and 1 <= int(text) <= len(choices):
            return choices[int(text) - 1]
        if text in choices:
            return text
        print_error(f"无效输入，请输入 1-{len(choices)} 之间的编号或完整选项名称。")


def ask_multi_choice(prompt, choices, allow_all=True):
    """Let the user pick several options: comma-separated numbers/names, or 'all'."""
    choices = [str(c) for c in choices]
    if not choices:
        raise ValueError("没有可选项。")
    for i, choice in enumerate(choices, 1):
        print(f"  {i}. {choice}")
    while True:
        text = _raw_input(f"{prompt}（输入编号或名称，多个用逗号分隔" + ("，输入 all 选择全部" if allow_all else "") + "）：")
        if allow_all and text.lower() in ("all", "全部"):
            return list(choices)
        parts = [p.strip() for p in re.split(r"[,，]", text) if p.strip()]
        selected = []
        valid = bool(parts)
        for part in parts:
            if part.isdigit() and 1 <= int(part) <= len(choices):
                item = choices[int(part) - 1]
            elif part in choices:
                item = part
            else:
                valid = False
                break
            if item not in selected:
                selected.append(item)
        if valid and selected:
            return selected
        print_error("输入无效，请按提示重新输入。")


def ask_column(columns, prompt):
    """Choose one column label from the given column collection."""
    cols = list(columns)
    names = [str(c) for c in cols]
    chosen = ask_choice(prompt, names)
    return cols[names.index(chosen)]


def ask_columns(columns, prompt):
    """Choose several column labels from the given column collection."""
    cols = list(columns)
    names = [str(c) for c in cols]
    chosen = ask_multi_choice(prompt, names)
    return [cols[names.index(name)] for name in chosen]


def ask_existing_file(prompt):
    while True:
        text = _raw_input(prompt).strip('"').strip("'")
        if not text:
            print_error("路径不能为空，请重新输入。")
            continue
        if os.path.isfile(text):
            return os.path.abspath(text)
        print_error(f"文件不存在：{text}")


def read_menu_choice(max_option, switch_max=0):
    """Read a menu number. '#n' jumps directly to main function n when switch_max allows it."""
    while True:
        raw = _raw_input("请输入选项编号：")
        if raw.startswith("#"):
            number = raw[1:]
            if switch_max and number.isdigit() and 1 <= int(number) <= switch_max:
                raise MenuSwitch(int(number))
            print_error(f"无效的切换指令，请输入 #1 至 #{switch_max} 之间的编号。")
            continue
        if raw.isdigit() and 0 <= int(raw) <= max_option:
            return int(raw)
        print_error(f"无效选项，请输入 0-{max_option} 之间的整数。")


def print_df(df, max_rows=50):
    if df is None:
        print_info("（无数据）")
        return
    if len(df) == 0:
        print_info("（无数据记录）")
        print(list(df.columns))
        return
    with pd.option_context("display.max_columns", None, "display.width", 200, "display.max_colwidth", 40):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"...（共 {len(df)} 行，仅显示前 {max_rows} 行）")
