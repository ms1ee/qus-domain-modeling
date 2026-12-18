"""Input validation helpers and console output utilities (Chinese prompts)."""
from __future__ import annotations

import os
from typing import Any, Iterable, Optional, Sequence

import pandas as pd

from analysis import NUMERICAL, infer_column_type

MODULE_KEYS = ("1", "2", "3", "4", "5", "6")


class NavigateSignal(BaseException):
    """Raised when the user types @<n> to switch module directly; @0 exits the program."""

    def __init__(self, target: str) -> None:
        super().__init__(target)
        self.target = target


def ask(prompt: str) -> str:
    """Read one line of input. '@n' input raises NavigateSignal for direct module switching."""
    while True:
        raw = input(prompt).strip()
        if not raw.startswith("@"):
            return raw
        code = raw[1:].strip()
        if code == "0" or code in MODULE_KEYS:
            raise NavigateSignal(code)
        print("无效的功能编号，可输入 @1~@6 直接切换功能，@0 退出程序。")


def ask_text(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = ask(prompt)
        if raw or allow_empty:
            return raw
        print("输入不能为空，请重新输入。")


def ask_int(prompt: str, min_value: Optional[int] = None, max_value: Optional[int] = None,
            default: Optional[int] = None) -> int:
    while True:
        raw = ask(prompt)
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


def ask_yes_no(prompt: str, default: Optional[bool] = None) -> bool:
    if default is None:
        hint = "[y/n]"
    else:
        hint = "[Y/n]" if default else "[y/N]"
    while True:
        raw = ask(f"{prompt} {hint}: ").lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes", "是"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("输入无效，请输入 y 或 n。")


def ask_path(prompt: str, must_exist: bool = True, extensions: Optional[Sequence[str]] = None) -> str:
    while True:
        raw = ask_text(prompt).strip('"')
        path = os.path.abspath(os.path.expanduser(raw))
        if must_exist and not os.path.isfile(path):
            print("文件不存在，请重新输入。")
            continue
        if extensions and os.path.splitext(path)[1].lower() not in [e.lower() for e in extensions]:
            print(f"文件格式不正确，仅支持: {', '.join(extensions)}")
            continue
        if not must_exist and not os.path.isdir(os.path.dirname(path)):
            print("输出目录不存在，请重新输入。")
            continue
        return path


def resolve_column(df: pd.DataFrame, raw: str) -> Any:
    """Resolve a column by exact name or 1-based index. Returns the original label or None."""
    columns = list(df.columns)
    text = raw.strip()
    for col in columns:
        if str(col) == text:
            return col
    if text.isdigit() and 1 <= int(text) <= len(columns):
        return columns[int(text) - 1]
    return None


def print_columns(df: pd.DataFrame) -> None:
    print("可用字段：")
    for index, col in enumerate(df.columns, start=1):
        print(f"  {index}. {col}")


def ask_column(df: pd.DataFrame, prompt: str = "请选择字段", numeric: bool = False) -> Any:
    print_columns(df)
    while True:
        raw = ask(f"{prompt}（输入编号或字段名）: ")
        if not raw:
            print("字段不能为空，请重新输入。")
            continue
        col = resolve_column(df, raw)
        if col is None:
            print("字段不存在，请输入列表中的编号或字段名。")
            continue
        if numeric and infer_column_type(df[col]) != NUMERICAL:
            print(f"字段 '{col}' 不是数值型字段，请重新选择。")
            continue
        return col


def print_title(text: str) -> None:
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)


def print_df(df: Optional[pd.DataFrame], max_rows: int = 20) -> None:
    if df is None:
        print("（无数据）")
        return
    if df.empty:
        print("（结果为空）")
        return
    with pd.option_context("display.max_columns", None,
                           "display.width", 200,
                           "display.max_colwidth", 50):
        print(df.head(max_rows).to_string())
    if len(df) > max_rows:
        print(f"（仅显示前 {max_rows} 行，共 {len(df)} 行）")


def print_dict(data: dict, indent: int = 0) -> None:
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            print_dict(value, indent + 1)
        elif isinstance(value, float):
            print(f"{pad}{key}: {value:.6f}")
        else:
            print(f"{pad}{key}: {value}")
