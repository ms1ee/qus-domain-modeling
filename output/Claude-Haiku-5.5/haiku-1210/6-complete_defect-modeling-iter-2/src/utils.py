"""Console input helpers with Chinese validation messages."""

import math
import os
import re
from typing import Any, List

import pandas as pd


class NavigateRequest(Exception):
    """Raised when the user types an '@' shortcut to jump to another function."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str, strip: bool = True) -> str:
    """Read one line of input. Input starting with '@' triggers a navigation request."""
    raw = input(prompt)
    stripped = raw.strip()
    if stripped.startswith("@"):
        raise NavigateRequest(stripped[1:].strip().lower())
    return stripped if strip else raw


def print_title(text: str) -> None:
    print()
    print("=" * 60)
    print(f"  {text}")
    print("=" * 60)


def ask_int(prompt: str, min_value: int = None, max_value: int = None, default: int = None) -> int:
    while True:
        text = ask(prompt)
        if text == "" and default is not None:
            return default
        try:
            value = int(text)
        except ValueError:
            print("输入错误：请输入整数。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：输入值不能大于 {max_value}。")
            continue
        return value


def ask_float(prompt: str, min_value: float = None, max_value: float = None) -> float:
    while True:
        text = ask(prompt)
        try:
            value = float(text)
        except ValueError:
            print("输入错误：请输入数字。")
            continue
        if not math.isfinite(value):
            print("输入错误：请输入有效的有限数字。")
            continue
        if min_value is not None and value < min_value:
            print(f"输入错误：输入值不能小于 {min_value}。")
            continue
        if max_value is not None and value > max_value:
            print(f"输入错误：输入值不能大于 {max_value}。")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = None) -> bool:
    while True:
        text = ask(prompt).lower()
        if text == "" and default is not None:
            return default
        if text in ("y", "yes", "是", "1"):
            return True
        if text in ("n", "no", "否", "0"):
            return False
        print("输入错误：请输入 y（是）或 n（否）。")


def ask_option(prompt: str, labels: List[str]) -> int:
    """Show numbered options and return the zero-based index of the chosen one."""
    for number, label in enumerate(labels, start=1):
        print(f"  {number}. {label}")
    return ask_int(prompt, 1, len(labels)) - 1


def ask_nonempty(prompt: str, strip: bool = True) -> str:
    while True:
        text = ask(prompt, strip=strip)
        if text.strip():
            return text
        print("输入错误：内容不能为空。")


def ask_existing_file(prompt: str) -> str:
    while True:
        path = ask_nonempty(prompt).strip('"').strip("'")
        if os.path.isfile(path):
            return os.path.abspath(path)
        print("输入错误：文件不存在，请重新输入。")


def _candidate_columns(df: pd.DataFrame, numeric_only: bool) -> List[Any]:
    columns = list(df.columns)
    if numeric_only:
        columns = [
            c for c in columns
            if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
        ]
        if not columns:
            raise ValueError("当前工作表没有可用的数值字段")
    if not columns:
        raise ValueError("当前工作表没有字段")
    return columns


def _print_columns(columns: List[Any]) -> None:
    print("可选字段：")
    for index, column in enumerate(columns, start=1):
        print(f"  {index}. {column}")


def ask_column(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> Any:
    """Ask the user to choose one column by index or name."""
    columns = _candidate_columns(df, numeric_only)
    _print_columns(columns)
    lookup = {str(c): c for c in columns}
    while True:
        text = ask_nonempty(prompt)
        if text.isdigit() and 1 <= int(text) <= len(columns):
            return columns[int(text) - 1]
        if text in lookup:
            return lookup[text]
        print("输入错误：请输入有效的字段序号或字段名称。")


def ask_column_list(df: pd.DataFrame, prompt: str, numeric_only: bool = False) -> List[Any]:
    """Ask the user to choose several columns (comma separated indices or names)."""
    columns = _candidate_columns(df, numeric_only)
    _print_columns(columns)
    lookup = {str(c): c for c in columns}
    while True:
        text = ask_nonempty(prompt)
        tokens = [t.strip() for t in re.split(r"[,，]", text) if t.strip()]
        selected: List[Any] = []
        valid = True
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(columns):
                column = columns[int(token) - 1]
            elif token in lookup:
                column = lookup[token]
            else:
                print(f"输入错误：无效的字段 '{token}'。")
                valid = False
                break
            if column not in selected:
                selected.append(column)
        if valid and selected:
            return selected
        if valid:
            print("输入错误：至少选择一个字段。")
