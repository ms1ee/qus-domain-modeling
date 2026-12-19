"""Input helpers: every user input is validated and error messages are in Chinese.

Typing /1 .. /6 at any input prompt switches directly to the corresponding function.
"""
import re

import pandas as pd

from data_io import is_numeric_series

JUMP_PATTERN = re.compile(r"^/([0-6])$")


class JumpRequest(Exception):
    """Raised when the user types /<n> to switch to another function directly."""

    def __init__(self, target):
        super().__init__(target)
        self.target = target


def read_input(prompt):
    """Read one line of input; raises JumpRequest for /<n> commands."""
    text = input(prompt).strip()
    match = JUMP_PATTERN.match(text)
    if match:
        raise JumpRequest(int(match.group(1)))
    return text


def ask_text(prompt, default=None):
    hint = f"（默认：{default}）" if default not in (None, "") else ""
    text = read_input(f"{prompt}{hint}: ")
    if text == "" and default is not None:
        return default
    return text


def ask_nonempty(prompt):
    while True:
        text = read_input(f"{prompt}: ")
        if text:
            return text
        print("输入不能为空，请重新输入。")


def ask_path(prompt):
    text = ask_nonempty(prompt)
    return text.strip('"').strip("'")


def ask_int(prompt, min_value, max_value, default=None):
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        text = read_input(f"{prompt}{hint}: ")
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if value < min_value or value > max_value:
            print(f"输入错误：请输入 {min_value} 至 {max_value} 之间的整数。")
            continue
        return value


def ask_float(prompt, min_value, max_value, default=None):
    hint = f"（默认：{default}）" if default is not None else ""
    while True:
        text = read_input(f"{prompt}{hint}: ")
        if text == "" and default is not None:
            return default
        try:
            value = float(text)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if value < min_value or value > max_value:
            print(f"输入错误：请输入 {min_value} 至 {max_value} 之间的数字。")
            continue
        return value


def ask_yes_no(prompt, default=False):
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        text = read_input(f"{prompt} {hint}: ").lower()
        if text == "":
            return default
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("输入错误：请输入 y 或 n。")


def ask_option(prompt, options):
    """Show numbered options and return the 0-based index of the chosen one."""
    for i, option in enumerate(options, 1):
        print(f"  {i}. {option}")
    while True:
        text = read_input(f"{prompt}（请输入编号）: ")
        if text.isdigit() and 1 <= int(text) <= len(options):
            return int(text) - 1
        print(f"输入错误：请输入 1 至 {len(options)} 之间的编号。")


def ask_column(prompt, df, numeric_only=False):
    """Ask for a field name or its number; returns the column label."""
    columns = [c for c in df.columns if not numeric_only or is_numeric_series(df[c])]
    if not columns:
        raise ValueError("当前数据中没有符合条件的字段。")
    print("可选字段：")
    for i, column in enumerate(columns, 1):
        print(f"  {i}. {column}")
    while True:
        text = read_input(f"{prompt}（输入字段名或编号）: ")
        if text == "":
            print("输入不能为空，请重新输入。")
            continue
        for column in columns:
            if str(column) == text:
                return column
        if text.isdigit() and 1 <= int(text) <= len(columns):
            return columns[int(text) - 1]
        print("输入错误：字段不存在或不符合要求，请重新输入。")


def parse_column_names(text, df):
    """Parse comma-separated field names/numbers; raises ValueError if invalid."""
    items = [t.strip() for t in text.split(",") if t.strip()]
    if not items:
        raise ValueError("请至少输入一个字段。")
    columns = list(df.columns)
    result = []
    for item in items:
        match = None
        for column in columns:
            if str(column) == item:
                match = column
                break
        if match is None and item.isdigit() and 1 <= int(item) <= len(columns):
            match = columns[int(item) - 1]
        if match is None:
            raise ValueError(f"字段“{item}”不存在。")
        if match not in result:
            result.append(match)
    return result


def ask_columns(prompt, df):
    print("可选字段：")
    for i, column in enumerate(df.columns, 1):
        print(f"  {i}. {column}")
    while True:
        text = read_input(f"{prompt}: ")
        try:
            return parse_column_names(text, df)
        except ValueError as exc:
            print(f"输入错误：{exc}")


def parse_index_selection(text, total):
    """Parse '1,3' or 'all' into a list of 0-based indexes."""
    if total <= 0:
        raise ValueError("没有可选择的工作表。")
    if text.strip().lower() == "all":
        return list(range(total))
    result = []
    for part in text.split(","):
        part = part.strip()
        if not part.isdigit() or not 1 <= int(part) <= total:
            raise ValueError(f"工作表编号“{part}”无效，请输入 1 至 {total} 之间的编号或 all。")
        index = int(part) - 1
        if index not in result:
            result.append(index)
    if not result:
        raise ValueError("请输入至少一个工作表编号。")
    return result
